from __future__ import annotations

import argparse
import json
import logging
import sqlite3
import subprocess
import sys
from contextlib import chdir
from pathlib import Path
from typing import TYPE_CHECKING

from . import __version__

if TYPE_CHECKING:
    from .project import Project


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ecc",
        description="Local code search, context and worker coordination.",
        usage="ecc [-C PATH] [--json] COMMAND ...",
        epilog="First time? Run ecc start in a project. Use ecc COMMAND --help for options.",
    )
    p.add_argument("-C", "--project", type=Path, help="select a project directory")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--json", action="store_true", help="emit structured output")
    p.add_argument("--verbose", "-v", action="store_true")
    p.add_argument("--quiet", "-q", action="store_true")
    commands = p.add_subparsers(dest="command", metavar="COMMAND")
    for name, help_text in {
        "start": "initialize, index and show next steps",
        "status": "show the last index, tasks and usage without scanning",
        "init": "create private project state",
        "doctor": "check SQLite and Git",
        "config": "show effective configuration",
    }.items():
        commands.add_parser(name, help=help_text)
    audit = commands.add_parser(
        "audit", help="check local privacy risks without indexing"
    )
    audit.add_argument("--paths", action="store_true", help="include finding locations")
    audit.add_argument("--strict", action="store_true", help="exit 1 for any finding")
    commands.add_parser(
        "review", help="summarize changes, impacted consumers and test gaps"
    )
    index = commands.add_parser("index", help="refresh changed files")
    index.add_argument("--rebuild", action="store_true")
    commands.add_parser("map", help="summarize the project")
    search = commands.add_parser("search", help="rank indexed excerpts")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--expand", action="store_true")
    context = commands.add_parser("context", help="assemble a reviewable task package")
    context.add_argument("task")
    context.add_argument(
        "--file", action="append", help="prioritize a required indexed file"
    )
    context.add_argument("--budget", type=int)
    context.add_argument("--session", default="default")
    for flag in ("explain", "expand", "dry-run", "hard"):
        context.add_argument("--" + flag, action="store_true")
    usage = commands.add_parser("usage", help="summarize locally prepared packages")
    usage.add_argument("--session")
    memory = commands.add_parser(
        "memory", help="manage local project notes"
    ).add_subparsers(dest="action", required=True)
    add = memory.add_parser("add")
    add.add_argument("content")
    add.add_argument(
        "--category",
        choices=[
            "decision",
            "issue",
            "observation",
            "solution",
            "preference",
            "failure",
        ],
        default="decision",
    )
    add.add_argument("--topic", default="")
    add.add_argument("--file", action="append")
    memory.add_parser("list")
    memory.add_parser("search").add_argument("query")
    memory.add_parser("delete").add_argument("id", type=int)
    memory.add_parser("export")
    memory.add_parser("import").add_argument("path")
    memory.add_parser("prune").add_argument("--apply", action="store_true")
    checkpoint = commands.add_parser(
        "checkpoint", help="save objective and working state"
    )
    checkpoint.add_argument("objective")
    for field in ("done", "pending", "blocker", "tests", "decision", "next"):
        checkpoint.add_argument("--" + field, required=field == "next")
    for name in ("handoff", "resume"):
        commands.add_parser(name, help="validate the last checkpoint").add_argument(
            "--size", choices=["micro", "standard", "detailed"], default="standard"
        )
    route = commands.add_parser("route", help="explain the selected role and skill")
    route.add_argument("task")
    route.add_argument("--skill")
    context.add_argument("--skill", help="override automatic routing")
    commands.add_parser("skills", help="inspect activation rules and instructions")
    commands.add_parser("agents", help="list single-session roles")
    verify = commands.add_parser(
        "verify", help="preview checks, execute only with --run"
    )
    verify.add_argument(
        "--check",
        choices=["tests", "format", "lint", "types", "build", "cargo", "clippy"],
        default="tests",
    )
    verify.add_argument("--manifest", help="indexed path to a Cargo.toml")
    verify.add_argument("--full", action="store_true")
    verify.add_argument(
        "--run", action="store_true", help="execute trusted project code locally"
    )
    commands.add_parser("providers", help="detect CLI tools without executing them")
    commands.add_parser(
        "record", help="record normalized provider usage JSON"
    ).add_argument("path")
    commands.add_parser(
        "backup", help="write a verified private SQLite snapshot"
    ).add_argument("path")
    commands.add_parser("clean", help="remove the derived index only").add_argument(
        "--apply", action="store_true"
    )
    commands.add_parser(
        "impact", help="trace consumers and affected tests"
    ).add_argument("files", nargs="*")
    commands.add_parser("duplicates", help="group identical indexed files")
    commands.add_parser("gaps", help="find source files without detected test links")
    from .tasks import register

    register(commands)
    commands.add_parser(
        "mcp", help="serve project tools over stdio until EOF"
    ).add_argument("--worker", help="enable manual task claims for a named worker")
    return p


def run(project: Project, a: argparse.Namespace) -> dict:
    if a.command in {"audit", "review"}:
        from .review import audit, review

        return (
            review(project)
            if a.command == "review"
            else audit(project, a.paths, a.strict)
        )
    if a.command in {"start", "status"}:
        from .dashboard import status

        return status(project, a.command == "start")
    if a.command in {"task", "team", "work"}:
        from .tasks import dispatch

        return dispatch(project, a)
    if a.command in {"impact", "duplicates", "gaps"}:
        from .analysis import analyze

        return analyze(project, a.command, getattr(a, "files", None))
    if a.command in {"index", "search", "map"}:
        from .index import overview, update
        from .search import rank

        if a.command == "index":
            return update(project, a.rebuild)
        update(project)
        if a.command == "map":
            return overview(project)
        if a.limit < 1:
            raise ValueError("Use a positive result limit")
        return {"results": rank(project, a.query, a.limit, a.expand)}
    if a.command in {"context", "usage"}:
        from .context import package, usage

        if a.command == "usage":
            from .adapters import measured

            return {**usage(project, a.session), **measured(project, a.session)}
        result = package(
            project,
            a.task,
            a.budget,
            a.session,
            a.expand,
            a.dry_run,
            a.hard,
            a.skill,
            focus=a.file,
        )
        if a.explain:
            a.json = True
        elif (
            not a.json
            and not a.quiet
            and (result["needs_review"] or result["over_budget"])
        ):
            logging.getLogger(__name__).warning(
                "Review context (estimated %s/%s tokens, %s omitted). Use --explain.",
                result["estimated_input"],
                result["budget"],
                len(result["omitted"]),
            )
        return result
    if a.command in {"memory", "checkpoint", "resume", "handoff"}:
        from .memory import command

        return command(project, a)
    if a.command in {"verify", "route", "skills", "agents"}:
        from .workflow import ROLES, registry, route, verify

        if a.command == "verify":
            return verify(project, a)
        if a.command == "route":
            return route(project, a.task, a.skill)
        if a.command == "skills":
            return registry(project)
        return {"roles": ROLES}
    if a.command in {"providers", "record"}:
        from .adapters import capabilities, measured

        return (
            capabilities()
            if a.command == "providers"
            else measured(project, path=a.path)
        )
    if a.command in {"backup", "clean"}:
        from .storage import backup, clean_index

        return (
            backup(project, a.path)
            if a.command == "backup"
            else clean_index(project, a.apply)
        )
    if a.command == "config":
        return {"path": str(project.config_path), **project.config}
    return project.status()


def output(a: argparse.Namespace, result: dict) -> int:
    from .dashboard import format_result, terminal_text

    if not a.quiet:
        text = None if a.json else format_result(a.command, result)
        if text is None:
            print(json.dumps(result, ensure_ascii=True, indent=None if a.json else 2))
        else:
            print(terminal_text(text))
    return result.get("exit_code", 0)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Allow output flags after a command without interpreting literal arguments after --.
    split = args.index("--") if "--" in args else len(args)
    flags = {"--json", "--quiet", "--verbose", "-v", "-q"}
    before = args[:split]
    a = parser().parse_args(
        [arg for arg in before if arg in flags]
        + [arg for arg in before if arg not in flags]
        + args[split:]
    )
    from .dashboard import discover, terminal_text, welcome
    from .project import Project, storage

    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING)
    try:
        start = (a.project or Path.cwd()).resolve(strict=True)
        if not start.is_dir():
            raise ValueError("Choose a directory with -C")
        init = a.command in ("start", "init")
        root = discover(start, init)
        if a.command is None:
            if not (storage(root) / "config.toml").is_file():
                return output(a, welcome(root))
            a.command = "status"
        with chdir(root):
            project = Project(init)
            try:
                logging.getLogger(__name__).info("State directory %s", project.home)
                if a.command == "mcp":
                    from .mcp import serve

                    return serve(project, a.worker)
                return output(a, run(project, a))
            finally:
                project.db.close()
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        OverflowError,
    ) as exc:
        message = terminal_text(str(exc))
        if a.json:
            print(json.dumps({"error": message}), file=sys.stderr)
        else:
            logging.getLogger(__name__).error("%s", message)
        return 1
