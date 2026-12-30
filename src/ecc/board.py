"""Transactional, project-local coordination for cooperating workers."""

import hashlib
import json
import re
import time
from pathlib import Path

from .index import update
from .privacy import SENSITIVE, excluded
from .project import Project, revision
from .workflow import route

LOCAL = ("impact", "gaps", "duplicates", "map", "context")
GATES = {"pytest": "tests", "cargo-test": "cargo", "lint": "lint"}
ACTIONS = (*LOCAL, *GATES, "manual", "assistant")


def setup(p: Project) -> None:
    p.db.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, action TEXT, skill TEXT, role TEXT,
        priority INTEGER, budget INTEGER, assigned TEXT, files TEXT, needs TEXT,
        state TEXT DEFAULT 'queued', worker TEXT, attempt INTEGER DEFAULT 0,
        expires INTEGER, result TEXT);
    CREATE TABLE IF NOT EXISTS events(
        seq INTEGER PRIMARY KEY, job INTEGER, event TEXT, worker TEXT,
        detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS events_job ON events(job,seq);
    """)


def safe(value: str, limit: int = 2000) -> str:
    if (
        not value.strip()
        or len(value) > limit
        or SENSITIVE.search(value)
        or "\0" in value
    ):
        raise ValueError("Empty, oversized or potentially sensitive text")
    return value


def identity(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,60}", safe(name)):
        raise ValueError("Use simple worker IDs")
    return name


def paths(p: Project, names: list[str]) -> list[str]:
    result = set()
    for name in names:
        path = Path(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or not path.parts
            or excluded(path, p)
            or path.resolve() != p.root / path
        ):
            raise ValueError(
                "Use project-relative, non-sensitive paths without symlinks"
            )
        result.add(path.as_posix())
    return sorted(result)


def event(
    p: Project,
    job: int,
    kind: str,
    worker: str | None = None,
    detail: str | None = None,
) -> None:
    p.db.execute(
        "INSERT INTO events(job,event,worker,detail) VALUES(?,?,?,?)",
        (job, kind, worker, detail),
    )


def get(p: Project, job: int) -> dict:
    row = p.db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
    if not row:
        raise ValueError(f"Unknown task {job}")
    data = dict(row)
    for k in ("files", "needs"):
        data[k] = json.loads(data[k])
    return data


def enqueue(p: Project, *args, **kwargs) -> dict:
    with p.db:
        p.db.execute("BEGIN IMMEDIATE")
        return insert(p, *args, **kwargs)


def team(p: Project, title: str, files: list[str], budget: int) -> dict:
    with p.db:
        p.db.execute("BEGIN IMMEDIATE")
        tasks = [
            insert(p, "Trace affected tests", "impact", files),
            insert(p, "Find files without test links", "gaps"),
            insert(p, "Locate duplicate sources", "duplicates"),
        ]
        tasks.append(
            insert(
                p,
                title,
                "context",
                files,
                needs=[t["id"] for t in tasks],
                budget=budget,
            )
        )
        return {"tasks": tasks, "final": tasks[-1]["id"]}


def insert(
    p: Project,
    title: str,
    action: str = "manual",
    files: list[str] | None = None,
    needs: list[int] | None = None,
    skill: str | None = None,
    assigned: str | None = None,
    priority: int = 0,
    budget: int = 1200,
) -> dict:
    if (
        action not in ACTIONS
        or not 1 <= budget <= 100000
        or not -100 <= priority <= 100
    ):
        raise ValueError("Invalid action, priority or budget")
    files = paths(p, files or [])
    needs = sorted(set(needs or []))
    if assigned:
        identity(assigned)
    if action in GATES:
        skill = "tests"
    choice = route(
        p,
        safe(title),
        skill or (action if action in ("impact", "duplicates", "gaps") else None),
    )
    for job in needs:
        if get(p, job)["state"] == "cancelled":
            raise ValueError("Dependency cancelled")
    job_id = p.db.execute(
        """INSERT INTO jobs(title,action,skill,role,priority,budget,assigned,files,needs)
        VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            title,
            action,
            choice["skill"],
            choice["role"],
            priority,
            budget,
            assigned,
            json.dumps(files),
            json.dumps(needs),
        ),
    ).lastrowid
    if job_id is None:
        raise ValueError("Could not allocate a task ID")
    event(p, job_id, "created")
    return get(p, job_id)


def overlaps(left: list[str], right: list[str]) -> bool:
    return any(
        a == b or a.startswith(b + "/") or b.startswith(a + "/")
        for a in left
        for b in right
    )


def expire(p: Project, now: int) -> None:
    for row in p.db.execute(
        "SELECT id,worker FROM jobs WHERE state='running' AND expires<=?", (now,)
    ).fetchall():
        event(p, row["id"], "expired", row["worker"])
        p.db.execute(
            "UPDATE jobs SET state='queued',worker=NULL,expires=NULL WHERE id=?",
            (row["id"],),
        )


def snapshot_id(p: Project) -> str:
    update(p)
    digest = hashlib.sha256(json.dumps(revision(), sort_keys=True).encode())
    for name, value in p.db.execute("SELECT path,digest FROM files ORDER BY path"):
        digest.update(name.encode())
        digest.update(b"\0")
        digest.update(value.encode())
    return digest.hexdigest()


def blockers(p: Project, task: dict, cache: dict[str, str]) -> list[int]:
    blocked = []
    for key in task["needs"]:
        prerequisite = get(p, key)
        if prerequisite["state"] != "done":
            blocked.append(key)
        elif prerequisite["action"] in GATES:
            if "snapshot" not in cache:
                cache["snapshot"] = snapshot_id(p)
            proof = json.loads(prerequisite["result"])
            if proof.get("snapshot") != cache["snapshot"]:
                blocked.append(key)
                p.db.execute("UPDATE jobs SET state='failed' WHERE id=?", (key,))
                event(
                    p,
                    key,
                    "stale",
                    detail="Verification no longer matches this project. Retry the check.",
                )
    if task["files"]:
        for row in p.db.execute(
            "SELECT id,files FROM jobs WHERE state='running' AND id!=?", (task["id"],)
        ):
            if overlaps(task["files"], json.loads(row["files"])):
                blocked.append(row["id"])
    return sorted(set(blocked))


def claim(
    p: Project,
    worker: str,
    job: int | None = None,
    lease: int = 600,
    actions: tuple = ACTIONS,
    role: str | None = None,
) -> dict:
    identity(worker)
    if not 1 <= lease <= 86400:
        raise ValueError("Lease must be between 1 and 86400 seconds")
    with p.db:
        p.db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        expire(p, now)
        candidates = p.db.execute(
            """SELECT id FROM jobs WHERE state='queued'
            AND (assigned IS NULL OR assigned=?) AND (? IS NULL OR id=?)
            AND (? IS NULL OR role=?) ORDER BY priority DESC,id""",
            (worker, job, job, role, role),
        )
        cache: dict[str, str] = {}
        for row in candidates:
            task = get(p, row[0])
            if task["action"] not in actions or blockers(p, task, cache):
                continue
            key = task["id"]
            p.db.execute(
                """UPDATE jobs SET state='running', worker=?, attempt=attempt+1,
              expires=?,result=NULL WHERE id=?""",
                (worker, now + lease, key),
            )
            event(p, key, "claimed", worker)
            current = get(p, key)
            current["inputs"] = {str(i): get(p, i)["result"] for i in task["needs"]}
            return current
        return {}


def transition(
    p: Project,
    job: int,
    op: str,
    worker: str | None = None,
    attempt: int | None = None,
    detail: str | None = None,
    lease: int = 600,
    *,
    verified: bool = False,
) -> dict:
    with p.db:
        p.db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        expire(p, now)
        task = get(p, job)
        state = task["state"]
        if op == "retry" and state == "failed":
            p.db.execute(
                "UPDATE jobs SET state='queued',result=NULL,worker=NULL WHERE id=?",
                (job,),
            )
        elif op == "cancel" and state in ("queued", "running", "failed"):
            p.db.execute(
                "UPDATE jobs SET state='cancelled',expires=NULL WHERE id=?", (job,)
            )
        elif op in ("renew", "finish", "fail", "note") and state == "running":
            if worker != task["worker"] or attempt != task["attempt"]:
                raise ValueError("Wrong worker or stale attempt")
            if op == "finish" and task["action"] in GATES and not verified:
                raise ValueError("This task requires a passing ecc task verify run")
            if op == "renew":
                if not 1 <= lease <= 86400:
                    raise ValueError("Invalid lease")
                p.db.execute("UPDATE jobs SET expires=? WHERE id=?", (now + lease, job))
            else:
                safe(detail or "", 16000)
                if op != "note":
                    status = "done" if op == "finish" else "failed"
                    p.db.execute(
                        "UPDATE jobs SET state=?,result=?,expires=NULL WHERE id=?",
                        (status, detail, job),
                    )
        else:
            raise ValueError(f"Cannot {op} a {state} task")
        event(p, job, op, worker, None if op == "finish" else detail)
        return get(p, job)


def inspect(p: Project, job: int | None = None) -> dict:
    with p.db:
        p.db.execute("BEGIN IMMEDIATE")
        expire(p, int(time.time()))
        if job is not None:
            task = get(p, job)
            task["events"] = [
                dict(r)
                for r in p.db.execute(
                    "SELECT * FROM events WHERE job=? ORDER BY seq", (job,)
                )
            ]
            task["blocked_by"] = (
                blockers(p, task, {}) if task["state"] == "queued" else []
            )
            return task
        cache: dict[str, str] = {}
        blocked = {
            row[0]: blockers(p, get(p, row[0]), cache)
            for row in p.db.execute(
                "SELECT id FROM jobs WHERE state='queued'"
            ).fetchall()
        }
        tasks = []
        for row in p.db.execute("SELECT id FROM jobs ORDER BY priority DESC,id"):
            task = get(p, row[0])
            task.pop("result")
            task["blocked_by"] = blocked.get(row[0], [])
            tasks.append(task)
        return {"tasks": tasks}
