import subprocess
from pathlib import Path

import pytest

from ecc import index, search


def test_update(project):
    assert index.update(project)["indexed"] == 0
    f = Path("é.py")
    f.write_text("def hello_world():\n    pass")
    assert index.update(project)["indexed"] == 1
    assert index.update(project)["unchanged"] == 1
    assert search.rank(project, "hello_world")[0]["reasons"]["symbol"]
    f.rename("new.py")
    assert index.update(project)["removed"] == 1
    Path("new.py").write_text("def broken(")
    index.update(project)
    assert not search.rank(project, "hello_world")
    Path("new.py").unlink()
    assert index.update(project)["removed"] == 1


def test_privacy(project):
    for name in (
        ".env.py",
        "credentials.json",
        "vendor/a.js",
        "key.py",
        "raw.md",
        "big.md",
        "custom.py",
    ):
        f = Path(name)
        f.parent.mkdir(exist_ok=True)
        f.write_text(
            {
                "key.py": "password = 'example'",
                "raw.md": "x\0",
                "big.md": "x" * 100,
            }.get(name, "example")
        )
    Path("ref.py").symlink_to("custom.py")
    project.config.update(max_bytes=50, exclude=["custom*"])
    assert index.update(project)["indexed"] == 0


def test_git(project):
    subprocess.run(["git", "init", "-q"], check=True)
    Path(".gitignore").write_text("ignored.py")
    Path("ignored.py").touch()
    Path("a.ts").write_text("export function checkLogin() {}")
    assert index.update(project)["indexed"] == 1
    assert search.rank(project, "checkLogin")[0]["path"] == "a.ts"


def test_fallback(project, monkeypatch):
    Path("readme.md").write_text("zebra")
    index.update(project)
    monkeypatch.setattr(search, "schema", lambda db: False)
    assert search.rank(project, "zebra")


def test_interrupt(project, monkeypatch):
    Path("a.py").write_text("old")
    index.update(project)
    Path("a.py").write_text("new")

    def fail(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(index, "analyze", fail)
    with pytest.raises(KeyboardInterrupt):
        index.update(project)
    assert search.rank(project, "old")


def test_worktree(project, monkeypatch):
    from ecc.project import Project, revision

    def git(*args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.com",
                *args,
            ],
            check=True,
        )

    git("init", "-q", "-b", "main")
    Path("main.py").write_text("first")
    git("add", "main.py")
    git("commit", "-qm", "fixture")
    git("worktree", "add", "-qb", "side", "../side")
    Path("main.py").write_text("second")
    index.update(project)
    assert "main.py" in index.changes()
    monkeypatch.chdir("../side")
    other = Project(True)
    try:
        index.update(other)
        assert revision()["branch"] == "side"
        assert other.home != project.home
        assert search.rank(other, "first")
        assert not search.rank(other, "second")
    finally:
        other.db.close()


def test_common_symbol_beats_references(project):
    for i in range(260):
        Path(f"reference{i}.py").write_text("login()")
    Path("z.py").write_text("def login():\n" + "    pass\n" * 40)
    index.update(project)
    result = search.rank(project, "login")[0]
    assert result["path"] == "z.py" and result["partial"]
    Path("z.py").unlink()
    index.update(project)
    assert project.db.execute("SELECT COUNT(*) FROM definitions").fetchone()[0] == 0
