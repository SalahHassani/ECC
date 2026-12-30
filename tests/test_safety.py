import os
from pathlib import Path

import pytest

from ecc.index import update
from ecc.project import Project
from ecc.safety import read_source
from ecc.scanner import python_stamp


def test_state_is_private(project):
    if os.name != "posix":
        pytest.skip("Unix permissions")
    for path in (project.config_path, project.home / "state.sqlite"):
        assert not path.stat().st_mode & 0o077
    project.home.chmod(0o755)
    with pytest.raises(ValueError, match="0700"):
        Project()


def test_state_inside_checkout(project, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(project.root / "public"))
    with pytest.raises(ValueError, match="outside"):
        Project(True)
    assert not Path("public").exists()


@pytest.mark.parametrize("name", ["workers.toml", "skills.toml", "state.sqlite-wal"])
def test_state_links(project, name):
    (project.home / name).symlink_to(project.root / "data.txt")
    with pytest.raises(ValueError, match="Unsafe private"):
        Project()


def test_source_swap(project, tmp_path):
    folder = Path("source")
    folder.mkdir()
    f = folder / "example.py"
    f.write_text("text")
    metadata = python_stamp(f)
    folder.rename(tmp_path / "external")
    folder.symlink_to(tmp_path / "external", target_is_directory=True)
    with pytest.raises((OSError, ValueError)):
        read_source(f, metadata, 512000)


def test_hardlink(project, tmp_path):
    f = tmp_path / "outside"
    f.write_text("outside")
    Path("app.py").hardlink_to(f)
    assert update(project)["indexed"] == 0


@pytest.mark.parametrize(
    "sample",
    ["Bearer abcdef", "eyJabcdefgh.eyJabcdefgh.abcdefgh", '{"private_key":"example"}'],
)
def test_sensitive_content_removed(project, sample):
    f = Path("example.txt")
    f.write_text("original")
    assert update(project)["indexed"] == 1
    f.write_text(sample)
    assert update(project)["removed"] == 1
    assert project.db.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 0


def test_file_changes_before_read(project):
    f = Path("a.py")
    f.write_text("old")
    original = python_stamp(f)
    f.write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        read_source(f, original, 1000)


def test_git_executable_does_not_use_checkout(project, monkeypatch):
    from ecc.project import git_executable

    sub = project.root / "src"
    sub.mkdir()
    (project.root / ".git").mkdir()
    tool = project.root / "git"
    tool.touch(mode=0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([".", str(project.root), ".."]))
    assert git_executable(sub) is None


def test_search_special_characters(project):
    from ecc.search import rank

    Path("demo.py").write_text("def example(): pass")
    update(project)
    assert rank(project, 'example " (special) * --')[0]["path"] == "demo.py"
    assert project.db.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1
