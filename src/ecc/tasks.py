import argparse


def register(commands) -> None:
    sub = commands.add_parser(
        "task", help="coordinate workers and manage task leases"
    ).add_subparsers(dest="op", required=True)
    add = sub.add_parser("add", help="enqueue work with optional dependencies")
    add.add_argument("title")
    add.add_argument(
        "--action",
        default="manual",
        help="manual, impact, gaps, duplicates, map, context or assistant",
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
    for op in ("finish", "fail", "note", "renew"):
        cmd = sub.add_parser(op)
        cmd.add_argument("id", type=int)
        cmd.add_argument("worker")
        cmd.add_argument("attempt", type=int)
        if op == "renew":
            cmd.add_argument("--lease", type=int, default=600)
        else:
            cmd.add_argument("detail")


def dispatch(p, a: argparse.Namespace) -> dict:
    from . import board

    board.setup(p)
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
