import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .project import Project


def backup(p: Project, target: str) -> dict:
    dest = Path(target).resolve()
    if dest.is_relative_to(p.root):
        raise ValueError("Choose a private location outside the project")
    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(dest)) as out:
        p.db.backup(out)
        if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Backup failed verification")
    return {"backup": str(dest), "verified": True}


def clean_index(p: Project, apply: bool) -> dict:
    if apply:
        with p.db:
            p.db.execute("BEGIN IMMEDIATE")
            p.db.execute("DROP TABLE IF EXISTS search_index")
            p.db.execute("DROP TABLE IF EXISTS definitions")
            p.db.execute("DROP TABLE IF EXISTS files")
        p.db.execute("VACUUM")
    return {
        "index_removed": apply,
        "preserved": ["notes", "checkpoints", "usage", "settings"],
    }
