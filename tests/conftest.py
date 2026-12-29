import pytest

from ecc.project import Project


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "private"))
    p = Project(True)
    yield p
    p.db.close()
