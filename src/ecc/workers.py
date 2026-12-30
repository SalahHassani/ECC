"""Bounded local worker pool. External dispatch is opt-in per task."""

import json
import os
import re
import signal
import sqlite3
import subprocess
import tempfile
import time
import tomllib
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

from . import board
from .analysis import analyze
from .context import package
from .index import overview, update
from .privacy import SENSITIVE
from .project import Project
from .safety import tool_environment


@dataclass(frozen=True)
class Assistant:
    argv: list[str]
    pass_env: tuple[str, ...]
    expected: str | None


def assistant_command(p: Project, name: str, expected: str | None) -> Assistant:
    path = p.home / "workers.toml"
    if not path.is_file() or path.is_symlink():
        raise ValueError(
            "Define a trusted worker in workers.toml beside the private config"
        )
    spec = tomllib.loads(path.read_text()).get(board.identity(name))
    if not isinstance(spec, dict):
        raise ValueError("Unknown assistant in workers.toml")
    cmd = spec.get("argv")
    if (
        not isinstance(cmd, list)
        or not cmd
        or not all(isinstance(s, str) and not SENSITIVE.search(s) for s in cmd)
    ):
        raise ValueError("Expected a trusted argv list")
    if not Path(cmd[0]).is_absolute() or not Path(cmd[0]).is_file():
        raise ValueError("Worker executable must be an absolute path")
    names = spec.get("pass_env", [])
    if not isinstance(names, list) or not all(
        isinstance(n, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", n) for n in names
    ):
        raise ValueError("pass_env must be a list of environment variable names")
    return Assistant(cmd, tuple(names), expected)


def active(p: Project, task: dict) -> bool:
    current = board.get(p, task["id"])
    return (
        current["state"] == "running"
        and current["attempt"] == task["attempt"]
        and current["expires"] > time.time()
    )


def invoke(cmd: Assistant, text: str, timeout: int, p: Project, task: dict) -> str:
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            cmd.argv,
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.DEVNULL,
            env={**tool_environment(cmd.pass_env), "ECC_WORKER_ACTIVE": "1"},
            start_new_session=os.name == "posix",
        ) as proc:
            deadline = time.monotonic() + timeout
            payload: bytes | None = text.encode()
            try:
                while True:
                    try:
                        proc.communicate(payload, timeout=0.5)
                        break
                    except subprocess.TimeoutExpired:
                        payload = None
                        if time.monotonic() >= deadline or not active(p, task):
                            raise ValueError(
                                "Assistant cancelled or timed out"
                            ) from None
            finally:
                if proc.poll() is None:
                    if os.name == "posix":
                        os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
        if proc.returncode:
            raise ValueError(f"Assistant exited with code {proc.returncode}")
        output.seek(0)
        data = output.read(64001)
        if len(data) > 64000:
            raise ValueError("Worker output too large")
        return board.safe(data.decode().strip(), 16000)


def compact(data: dict) -> str:
    """Bound large inventories while keeping counts and disclosing omissions."""
    summary = {}
    for key, value in data.items():
        if isinstance(value, list):
            summary[key] = {"count": len(value), "sample": value[:8]}
        elif key != "via":
            summary[key] = value
    text = json.dumps(summary, ensure_ascii=False)
    if len(text) > 2400:
        return text[:2300] + "… [truncated, rerun the analysis for details]"
    return text


def execute(p: Project, task: dict, cmd: Assistant | None) -> str:
    action = task["action"]
    if action == "map":
        return compact(overview(p))
    if action in ("impact", "gaps", "duplicates"):
        return compact(analyze(p, action, task["files"], refresh=False))
    if action not in ("context", "assistant"):
        raise ValueError("Unsupported worker action")
    result = prompt(p, task, expected=cmd.expected if cmd else None)
    if action == "assistant":
        if not cmd:
            raise ValueError("Missing assistant authorization")
        if not active(p, task):
            raise ValueError("Claim lost before dispatch")
        return invoke(cmd, result["text"], p.config["verify_timeout"], p, task)
    return result["text"]


def run_one(task: dict, cmd: Assistant | None) -> dict:
    p = Project()
    try:
        try:
            detail = board.safe(execute(p, task, cmd), 16000)
            op = "finish"
        except (
            ValueError,
            OSError,
            sqlite3.Error,
            subprocess.SubprocessError,
        ) as error:
            detail = (
                str(error)
                if isinstance(error, ValueError) and not SENSITIVE.search(str(error))
                else "Worker failed. Inspect configuration and retry."
            )
            op = "fail"
        try:
            current = board.transition(
                p, task["id"], op, task["worker"], task["attempt"], detail
            )
            return {
                "id": task["id"],
                "worker": task["worker"],
                "state": current["state"],
            }
        except ValueError:
            return {"id": task["id"], "state": "claim lost"}
    finally:
        p.db.close()


def work(p: Project, a) -> dict:
    if os.getenv("ECC_WORKER_ACTIVE"):
        raise ValueError("Nested worker execution disabled")
    if not 1 <= a.jobs <= 8 or not 1 <= a.limit <= 100:
        raise ValueError("Use 1–8 jobs and a limit of 1–100 tasks")
    if a.expect is not None and (
        not a.assistant or not a.run or not re.fullmatch("[a-f0-9]{64}", a.expect)
    ):
        raise ValueError("--expect needs a SHA-256 digest, --assistant and --run")
    board.identity(a.worker)
    cmd = None
    actions: tuple[str, ...] = board.LOCAL
    if a.assistant:
        if a.id is None or a.jobs != 1:
            raise ValueError("Assistant dispatch requires --id and one worker")
        cmd = assistant_command(p, a.assistant, a.expect)
        actions = ("assistant",)
    if a.id is not None and board.get(p, a.id)["action"] not in actions:
        raise ValueError(
            "Manual tasks require a claim. Assistant tasks require --assistant and --id."
        )
    if not a.run:
        tasks = [
            t
            for t in board.inspect(p)["tasks"]
            if t["action"] in actions
            and t["state"] == "queued"
            and (a.id is None or t["id"] == a.id)
            and (not a.role or t["role"] == a.role)
            and t["assigned"] in (None, a.worker)
        ]
        if cmd and tasks and not tasks[0]["blocked_by"]:
            task = tasks[0]
            task["inputs"] = {str(i): board.get(p, i)["result"] for i in task["needs"]}
            prepared = prompt(p, task, preview=True)
            return {
                "assistant": a.assistant,
                "executable": cmd.argv[0],
                "pass_env": cmd.pass_env,
                "executed": False,
                "prompt": prepared["text"],
                "estimated_input": prepared["estimated_input"],
                "prompt_sha256": prepared["prompt_sha256"],
                "omitted": prepared["omitted"],
            }
        return {
            "preview": tasks[: a.limit],
            "assistant": a.assistant,
            "executed": False,
        }
    update(p)
    results: list[dict] = []
    limit = 1 if a.id is not None else a.limit
    pending: set = set()
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        while len(results) < limit:
            while len(pending) < a.jobs and len(pending) + len(results) < limit:
                task = board.claim(
                    p,
                    a.worker,
                    a.id,
                    lease=min(86400, 600 + p.config["verify_timeout"]),
                    actions=actions,
                    role=a.role,
                )
                if not task:
                    break
                pending.add(pool.submit(run_one, task, cmd))
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            results.extend(f.result() for f in done)
    failed = any(r["state"] != "done" for r in results)
    return {
        "results": sorted(results, key=lambda r: r["id"]),
        "exit_code": 1 if failed else 0 if results else 2,
    }


def prompt(
    p: Project, task: dict, *, preview: bool = False, expected: str | None = None
) -> dict:
    evidence = json.dumps(
        {"files": task["files"], "dependencies": task["inputs"]}, ensure_ascii=False
    )
    return package(
        p,
        task["title"],
        task["budget"],
        "workers",
        hard=True,
        skill=task["skill"],
        evidence=evidence,
        dry_run=preview,
        refresh=preview,
        expected_digest=expected,
        focus=task["files"],
    )
