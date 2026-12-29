"""Bounded local worker pool. External dispatch is opt-in per task."""

import json
import os
import signal
import sqlite3
import subprocess
import tempfile
import time
import tomllib
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from . import board
from .analysis import analyze
from .context import package
from .index import overview, update
from .privacy import SENSITIVE
from .project import Project


def assistant_command(p: Project, name: str) -> list[str]:
    path = p.home / "workers.toml"
    if not path.is_file() or path.is_symlink():
        raise ValueError(
            "Define a trusted worker in workers.toml beside the private config"
        )
    spec = tomllib.loads(path.read_text()).get(board.identity(name))
    cmd = spec.get("argv") if isinstance(spec, dict) else None
    if (
        not isinstance(cmd, list)
        or not cmd
        or not all(isinstance(s, str) and not SENSITIVE.search(s) for s in cmd)
    ):
        raise ValueError("Expected a trusted argv list")
    if not Path(cmd[0]).is_absolute() or not Path(cmd[0]).is_file():
        raise ValueError("Worker executable must be an absolute path")
    return cmd


def active(p: Project, task: dict) -> bool:
    current = board.get(p, task["id"])
    return (
        current["state"] == "running"
        and current["attempt"] == task["attempt"]
        and current["expires"] > time.time()
    )


def invoke(cmd: list[str], text: str, timeout: int, p: Project, task: dict) -> str:
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "ECC_WORKER_ACTIVE": "1"},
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


def execute(p: Project, task: dict, cmd: list[str] | None) -> str:
    action = task["action"]
    if action == "map":
        return compact(overview(p))
    if action in ("impact", "gaps", "duplicates"):
        return compact(analyze(p, action, task["files"], refresh=False))
    if action not in ("context", "assistant"):
        raise ValueError("Unsupported worker action")
    evidence = json.dumps(
        {"files": task["files"], "dependencies": task["inputs"]}, ensure_ascii=False
    )
    result = package(
        p,
        task["title"],
        task["budget"],
        "workers",
        hard=True,
        skill=task["skill"],
        evidence=evidence,
        refresh=False,
        focus=task["files"],
    )
    if action == "assistant":
        if not cmd:
            raise ValueError("Missing assistant authorization")
        if not active(p, task):
            raise ValueError("Claim lost before dispatch")
        return invoke(cmd, result["text"], p.config["verify_timeout"], p, task)
    return result["text"]


def run_one(task: dict, cmd: list[str] | None) -> dict:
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
    board.identity(a.worker)
    cmd = None
    actions: tuple[str, ...] = board.LOCAL
    if a.assistant:
        if a.id is None or a.jobs != 1:
            raise ValueError("Assistant dispatch requires --id and one worker")
        cmd = assistant_command(p, a.assistant)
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
