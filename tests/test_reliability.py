import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ecc.index import update
from ecc.project import Project
from ecc.search import rank


def test_concurrent(project):
    for i in range(50):
        Path(f"file{i}.py").write_text(f"value = {i}")

    def work(_):
        p = Project()
        try:
            return update(p)
        finally:
            p.db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(r["indexed"] for r in pool.map(work, range(4))) == 50
    assert len(rank(project, "value")) == 12


def test_crash_recovery(project):
    Path("app.py").write_text("value")
    update(project)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from ecc.project import Project; import os; db=Project().db; db.execute('DELETE FROM files'); os._exit(9)",
        ],
        check=False,
    )
    assert result.returncode == 9
    assert rank(project, "value")


def test_broken_db(project):
    from ecc.cli import main

    project.db.close()
    (project.home / "state.sqlite").write_bytes(b"corrupted")
    assert main(["doctor"]) == 1


def test_backup(project, tmp_path):
    import sqlite3

    from ecc.cli import main

    Path("app.py").write_text("value")
    assert main(["memory", "add", "remember"]) == 0
    target = tmp_path / "backup"
    assert main(["backup", str(target)]) == 0
    assert target.stat().st_mode & 0o077 == 0
    assert main(["backup", str(target)]) == 1
    assert main(["clean", "--apply"]) == 0
    assert project.db.execute("SELECT content FROM notes").fetchone()[0] == "remember"
    db = sqlite3.connect(target)
    assert db.execute("SELECT path FROM files").fetchone()[0] == "app.py"
    db.close()
