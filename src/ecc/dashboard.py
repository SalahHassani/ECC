"""Small project summary. Status never scans source contents."""

from pathlib import Path

from .project import Project, git, revision, storage


def discover(start: Path, init: bool = False) -> Path:
    """Stop at a Git boundary, including worktrees and nested checkouts."""
    for candidate in (start, *start.parents):
        marker = candidate / ".git"
        if marker.is_symlink():
            raise ValueError("Refusing to follow a linked Git directory")
        if marker.exists():
            if candidate == start:
                return start
            top = git("rev-parse", "--show-toplevel", cwd=start)
            return candidate if top and Path(top) == candidate else start
        if not init and (storage(candidate) / "config.toml").is_file():
            return candidate
    return start


def welcome(root: Path) -> dict:
    return {
        "initialized": False,
        "root": str(root),
        "text": f"ECC  ·  {root}\n\n  ecc init      Create private settings only\n  ecc start     Initialize and index this project\n  ecc --help    Browse commands\n\nReview exclusions with ecc config before indexing sensitive projects.",
    }


def status(p: Project, refresh: bool) -> dict:
    scan = None
    if refresh:
        from .index import update

        scan = update(p)
    db = p.db
    tables = {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    langs = (
        dict(
            db.execute(
                "SELECT language,count(*) FROM files GROUP BY language ORDER BY 2 DESC,1"
            )
        )
        if "files" in tables
        else {}
    )
    tasks = (
        dict(
            db.execute("SELECT state,count(*) FROM jobs GROUP BY state ORDER BY state")
        )
        if "jobs" in tables
        else {}
    )
    notes = (
        db.execute(
            "SELECT count(*) FROM notes WHERE category!='checkpoint'"
        ).fetchone()[0]
        if "notes" in tables
        else 0
    )
    checkpoints = (
        db.execute("SELECT count(*) FROM notes WHERE category='checkpoint'").fetchone()[
            0
        ]
        if "notes" in tables
        else 0
    )
    usage = (
        db.execute("SELECT coalesce(sum(estimate),0) FROM packages").fetchone()[0]
        if "packages" in tables
        else 0
    )
    state = revision()
    count = sum(langs.values())
    lines = [
        f"ECC  ·  {p.root}",
        f"{state['branch'] or 'local'}  ·  {(state['commit'] or 'no commit')[:10]}  ·  {p.config['profile']} profile",
        "",
        f"Last index    {count:,} files"
        + (
            "  ·  " + ", ".join(f"{n} {lang}" for lang, n in list(langs.items())[:5])
            if langs
            else ""
        ),
        f"Memory        {notes} notes  ·  {checkpoints} checkpoints",
        "Tasks         "
        + (", ".join(f"{n} {state}" for state, n in tasks.items()) or "none"),
        f"Packages      {usage:,} estimated input tokens",
    ]
    if scan:
        lines.append(
            f"Refresh       {scan['indexed']} indexed, {scan['unchanged']} unchanged, {scan['removed']} removed  ·  {scan['scanner']} / {scan['backend']}"
        )
    next_steps = []
    if not count:
        next_steps.append("ecc config" if refresh else "ecc index")
    else:
        next_steps.extend(
            [
                "ecc map",
                'ecc search "symbol"',
                'ecc context "Describe your task" --dry-run',
            ]
        )
    if any(tasks.get(key) for key in ("failed", "running", "queued")):
        next_steps.insert(0, "ecc task list")
    if checkpoints:
        next_steps.insert(0, "ecc resume")
    lines.extend(["", "Next commands", *("  " + cmd for cmd in next_steps)])
    return {
        "initialized": True,
        "root": str(p.root),
        **state,
        "profile": p.config["profile"],
        "files": count,
        "languages": langs,
        "tasks": tasks,
        "notes": notes,
        "checkpoints": checkpoints,
        "estimated_input": usage,
        "refresh": scan,
        "next": next_steps,
        "text": "\n".join(lines),
    }


def terminal_text(text: str) -> str:
    return "".join(
        c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in text
    )


def format_result(command: str, data: dict) -> str | None:
    if "text" in data:
        return data["text"]
    if command == "init":
        return f"ECC is ready in {data['root']}\nSettings  {data['config']}\nNext      ecc index"
    if command == "search":
        blocks = []
        for hit in data["results"]:
            header = f"{hit['path']}:{hit['start']}  ·  " + ", ".join(hit["reasons"])
            code = "\n".join(
                f"{i:>5}  {line}"
                for i, line in enumerate(hit["excerpt"].splitlines(), hit["start"])
            )
            blocks.append(
                header
                + "\n"
                + code
                + ("\n  … excerpt truncated" if hit["partial"] else "")
            )
        return (
            "\n\n".join(blocks)
            or "No matches. Try a shorter symbol or inspect indexed paths with ecc map."
        )
    if command in {"team", "task"} and "tasks" in data:
        lines = []
        for task in data["tasks"]:
            blocked = task.get("blocked_by", [])
            status = (
                "waiting on " + ",".join(map(str, blocked))
                if blocked
                else task["state"]
            )
            owner = task["worker"] or task["assigned"] or task["role"]
            lines.append(f"#{task['id']:<4} {status:<16} {owner:<14} {task['title']}")
        if command == "team":
            lines.extend(
                [
                    "",
                    "Preview with ecc work",
                    f"After execution, inspect ecc task show {data['final']}",
                ]
            )
        return "\n".join(lines) or 'No tasks yet. Try ecc task add "Review changes".'
    return None
