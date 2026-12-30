import argparse


def register(commands) -> None:
    team = commands.add_parser(
        "team", help="queue three project checks and a joint handoff"
    )
    team.add_argument("title")
    team.add_argument("--file", action="append", default=[])
    team.add_argument("--budget", type=int, default=4000)
    work = commands.add_parser("work", help="preview or run queued tasks")
    work.add_argument("--worker", default="local")
    work.add_argument("--role")
    work.add_argument("--jobs", type=int, default=1)
    work.add_argument("--limit", type=int, default=20)
    work.add_argument("--id", type=int)
    work.add_argument(
        "--assistant", help="trusted assistant name, requires one explicit task ID"
    )
    work.add_argument(
        "--expect",
        help="require a reviewed SHA-256 prompt digest for assistant dispatch",
    )
    work.add_argument("--run", action="store_true")
    sub = commands.add_parser(
        "task", help="coordinate workers and manage task leases"
    ).add_subparsers(dest="op", required=True)
    add = sub.add_parser("add", help="enqueue work with optional dependencies")
    add.add_argument("title")
    add.add_argument(
        "--action",
        default="manual",
        help="manual, impact, gaps, duplicates, map, context, pytest, cargo-test, lint or assistant",
    )
    add.add_argument("--file", action="append")
    add.add_argument("--after", type=int, action="append")
    add.add_argument("--assign")
    add.add_argument("--skill")
    add.add_argument("--priority", type=int, default=0)
    add.add_argument("--budget", type=int, default=1200)
    sub.add_parser("list")
    for op in ("show", "cancel", "retry"):
        sub.add_parser(op).add_argument("id", type=int)
    claim = sub.add_parser("claim", help="claim a specific or the next available task")
    claim.add_argument("worker")
    claim.add_argument("--id", type=int)
    claim.add_argument("--role")
    claim.add_argument("--lease", type=int, default=600)
    for op in ("finish", "fail", "note", "renew", "verify"):
        cmd = sub.add_parser(op)
        cmd.add_argument("id", type=int)
        cmd.add_argument("worker")
        cmd.add_argument("attempt", type=int)
        if op == "verify":
            cmd.add_argument(
                "--run", action="store_true", help="execute trusted project checks"
            )
        elif op == "renew":
            cmd.add_argument("--lease", type=int, default=600)
        else:
            cmd.add_argument("detail")


def dispatch(p, a: argparse.Namespace) -> dict:
    from . import board

    board.setup(p)
    if a.command == "team":
        return board.team(p, a.title, a.file, a.budget)
    if a.command == "work":
        from .workers import work

        return work(p, a)
    if a.op == "add":
        return board.enqueue(
            p,
            a.title,
            a.action,
            a.file,
            a.after,
            a.skill,
            a.assign,
            a.priority,
            a.budget,
        )
    if a.op in {"list", "show"}:
        return board.inspect(p, getattr(a, "id", None))
    if a.op == "claim":
        task = board.claim(p, a.worker, a.id, a.lease, role=a.role)
        return task or {"reason": "No eligible work", "exit_code": 2}
    if a.op == "verify":
        return gate(p, a)
    if a.op in {"retry", "cancel"}:
        return board.transition(p, a.id, a.op)
    return board.transition(
        p,
        a.id,
        a.op,
        a.worker,
        a.attempt,
        getattr(a, "detail", None),
        getattr(a, "lease", 600),
    )


def gate(p, a: argparse.Namespace) -> dict:
    import json

    from . import board
    from .workflow import verify

    task = board.inspect(p, a.id)
    if (
        task["action"] not in board.GATES
        or task["state"] != "running"
        or (task["worker"], task["attempt"]) != (a.worker, a.attempt)
    ):
        raise ValueError("Claim a verification task first and use its current attempt")
    initial = board.snapshot_id(p) if a.run else None
    result = verify(
        p,
        argparse.Namespace(check=board.GATES[task["action"]], full=True, run=a.run),
        refresh=not a.run,
    )
    if a.run:
        proof = {k: result[k] for k in ("scope", "counts", "exit_code")}
        proof["check"] = task["action"]
        proof["snapshot"] = initial
        if result["exit_code"] == 0 and board.snapshot_id(p) != initial:
            proof["check_exit_code"] = proof["exit_code"]
            proof["exit_code"] = 1
            result["exit_code"] = 1
            result["reason"] = (
                "Indexed files or Git revision changed during verification. Retry the check."
            )
            proof["reason"] = result["reason"]
        op = "finish" if result["exit_code"] == 0 else "fail"
        result["task_state"] = board.transition(
            p, a.id, op, a.worker, a.attempt, json.dumps(proof), verified=True
        )["state"]
    return result
