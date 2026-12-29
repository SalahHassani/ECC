import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .index import changes, is_test, update
from .privacy import SENSITIVE, clean
from .project import Project

# Role, activation words, task guidance and verification.
SKILLS = {
    "security": (
        "reviewer",
        "security privacy permissions",
        "Trace trust boundaries and check denial paths.",
    ),
    "debug": (
        "debugger",
        "bug fix fail failing debug error",
        "Reproduce the failure, isolate the cause and add a regression test.",
    ),
    "optimize": (
        "implementer",
        "optimize performance latency speed",
        "Measure a baseline and repeat the same workload after changes.",
    ),
    "review": (
        "reviewer",
        "review audit",
        "Cite concrete defects by file and line. Check each failure scenario.",
    ),
    "tests": (
        "verifier",
        "test tests coverage",
        "Cover boundary and failure cases. Run the affected suite.",
    ),
    "refactor": (
        "implementer",
        "refactor simplify",
        "Preserve public behavior and compare tests before and after.",
    ),
    "docs": (
        "implementer",
        "doc docs documentation readme",
        "Use runnable examples and verify them against the CLI.",
    ),
    "design": (
        "planner",
        "architecture design plan",
        "Identify constraints, tradeoffs and a falsifiable acceptance check.",
    ),
    "release": (
        "verifier",
        "release publish package",
        "Check the built distribution in a clean environment before release.",
    ),
    "dependencies": (
        "planner",
        "dependency dependencies import",
        "Trace consumers and verify compatible versions.",
    ),
    "feature": (
        "implementer",
        "implement build feature add create",
        "Keep the change scoped and test the public interface.",
    ),
    "edit": (
        "implementer",
        "edit change update rename",
        "Check affected callers and verify the smallest useful change.",
    ),
    "explore": (
        "planner",
        "where how explain",
        "Answer from cited project evidence and identify missing context.",
    ),
}
ROLES = sorted({v[0] for v in SKILLS.values()})


def registry(p: Project) -> dict:
    skills = dict(SKILLS)
    path = p.home / "skills.toml"
    if path.exists():
        for name, data in tomllib.loads(path.read_text()).items():
            if not isinstance(data, dict):
                raise ValueError("Expected a skill table")
            fields = [data.get(k) for k in ("role", "keywords", "instruction")]
            if fields[0] not in ROLES or not all(
                isinstance(s, str) and s and not SENSITIVE.search(s) for s in fields
            ):
                raise ValueError("Invalid skill definition")
            skills[name] = (str(fields[0]), str(fields[1]), str(fields[2]))
    return skills


def route(p: Project, task: str, override: str | None = None) -> dict:
    skills = registry(p)
    words = set(re.findall(r"\w+", task.lower()))
    name = override or next(
        (k for k, v in skills.items() if words.intersection(v[1].split())), "explore"
    )
    if name not in skills:
        raise ValueError("Unknown skill")
    role, keywords, instruction = skills[name]
    return {
        "skill": name,
        "role": role,
        "instruction": instruction,
        "reason": "manual"
        if override
        else sorted(words.intersection(keywords.split())) or "default",
    }


def verify(p: Project, a) -> dict:
    update(p)
    indexed = {r[0] for r in p.db.execute("SELECT path FROM files")}
    modified = changes() & indexed
    stems = {Path(f).stem for f in modified}
    tests = sorted(
        f
        for f in indexed
        if is_test(f)
        and f.endswith(".py")
        and (f in modified or any(s in Path(f).stem for s in stems))
    )
    commands = {
        "tests": [sys.executable, "-m", "pytest", "-q"],
        "lint": ["ruff", "check", "."],
        "format": ["ruff", "format", "--check", "."],
        "types": ["mypy", "."],
        "build": [sys.executable, "-m", "build", "--no-isolation"],
    }
    cmd = commands[a.check]
    targeted = a.check == "tests" and not a.full
    if targeted and not tests:
        return {
            "text": "No matching changed Python tests. Use --full for a full suite.",
            "exit_code": 2,
        }
    if targeted:
        cmd += ["--", *tests]
    result: dict = {
        "argv": cmd,
        "scope": "targeted" if targeted else "full",
        "executed": False,
    }
    if not a.run:
        return result
    executable = shutil.which(cmd[0])
    if not executable:
        raise ValueError("Missing verification tool: " + cmd[0])
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            [executable, *cmd[1:]],
            stdout=output,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=os.name == "posix",
        ) as proc:
            try:
                code = proc.wait(timeout=p.config["verify_timeout"])
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                if os.name == "posix":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
                raise
        size = output.tell()
        output.seek(max(0, size - 12000))
        log = clean(output.read().decode(errors="replace"))
    counts = {
        kind: int(num)
        for num, kind in re.findall(
            r"(\d+) (passed|failed|skipped|errors?|warnings?|xfailed|xpassed)\b", log
        )
    }
    result.update(
        executed=True,
        exit_code=code,
        counts=counts,
        summary=log[-3000:],
        truncated=size > 12000 or len(log) > 3000,
    )
    if p.config["refresh_after_verify"]:
        result["refresh"] = update(p)
    return result
