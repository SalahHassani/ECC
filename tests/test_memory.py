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


def test_unlinked_memory_does_not_scan(project, monkeypatch):
    def fail(_):
        raise AssertionError("Unexpected repository scan")

    assert main(["memory", "add", "remember this"]) == 0
    monkeypatch.setattr("ecc.memory.update", fail)
    assert main(["memory", "search", "remember"]) == 0


def test_linked_memory_still_refreshes(project, capsys):
    Path("a.py").write_text("initial")
    assert main(["-q", "memory", "add", "check implementation", "--file", "a.py"]) == 0
    Path("a.py").write_text("new")
    assert main(["memory", "search", "check"]) == 0
    assert json.loads(capsys.readouterr().out)["notes"][0]["stale"]
