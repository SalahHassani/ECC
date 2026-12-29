import argparse
import json
import logging
import sqlite3
import subprocess

from . import __version__
from .project import Project


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ecc", description="Build compact local context for coding assistants."
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--json", action="store_true", help="emit structured output")
    p.add_argument("--verbose", "-v", action="store_true")
    p.add_argument("--quiet", "-q", action="store_true")
    commands = p.add_subparsers(dest="command", required=True)
    for name, help_text in {
        "init": "create private project state",
        "doctor": "check SQLite and Git",
        "config": "show effective configuration",
    }.items():
        commands.add_parser(name, help=help_text)
    return p


def run(project: Project, a: argparse.Namespace) -> dict:
    if a.command == "config":
        return {"path": str(project.config_path), **project.config}
    return project.status()


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING)
    try:
        project = Project(a.command == "init")
        try:
            logging.getLogger(__name__).info("State directory %s", project.home)
            result = run(project, a)
            if not a.quiet:
                print(
                    json.dumps(result, ensure_ascii=True, indent=None if a.json else 2)
                    if a.json or "text" not in result
                    else result["text"]
                )
            return result.get("exit_code", 0)
        finally:
            project.db.close()
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 1
