import json
from pathlib import Path

from ecc.cli import main
from ecc.context import package
from ecc.index import update
from ecc.memory import add, records, setup


def test_stale(project):
    Path("a.py").write_text("one")
    update(project)
    setup(project)
    for n in (1, 0):
        assert add(project, "login uses cookies", files=["a.py"])["added"] == n
    assert "cookies" in package(project, "login")["text"]
    Path("a.py").write_text("two")
    assert "cookies" not in package(project, "login")["text"]
    assert records(project)[0]["stale"]


def test_conflict(project):
    for value in ("yes", "no"):
        assert main(["memory", "add", value, "--topic", "shipping"]) == 0
    assert all(n["conflict"] for n in records(project))
    assert not package(project, "shipping")["included"]


def test_checkpoint(project, capsys):
    assert main(["-q", "checkpoint", "fix", "--next", "test"]) == 0
    Path("new.md").touch()
    assert main(["--json", "resume"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["checkpoint"]["changed"] == ["new.md"]
    assert "STALE" in result["text"]
