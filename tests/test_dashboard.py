import json
import subprocess
from pathlib import Path

from ecc.cli import main
from ecc.project import storage


def test_first_run(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "private"))
    assert main(["-C", str(root)]) == 0
    assert "ecc start" in capsys.readouterr().out
    assert not storage(root).exists()
    (root / "app.py").write_text("print(1)")
    assert main(["-C", str(root), "start", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["files"] == 1 and data["refresh"]["indexed"] == 1
    assert Path.cwd() == tmp_path
    (root / "other.py").touch()
    assert main(["-C", str(root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["files"] == 1


def test_nested_git(project, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q"], check=True)
    Path("src").mkdir()
    monkeypatch.chdir("src")
    assert main(["init", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["root"] == str(project.root)
    assert not storage(Path.cwd()).exists()
    subprocess.run(["git", "init", "-q"], check=True)
    assert main(["--json"]) == 0
    assert not json.loads(capsys.readouterr().out)["initialized"]


def test_render_and_json(project, capsys):
    Path("hello.py").write_text("# hello\x1b[31m")
    assert main(["search", "hello"]) == 0
    out = capsys.readouterr().out
    assert "hello.py:1" in out and "\x1b" not in out
    assert main(["search", "hello", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["results"][0]["path"] == "hello.py"
    assert main(["search", "missing"]) == 0
    assert "No matches" in capsys.readouterr().out


def test_status_memory(project, capsys):
    assert main(["memory", "add", "remember", "-q"]) == 0
    assert main(["task", "add", "review", "--quiet"]) == 0
    assert main(["status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["notes"] == 1 and data["tasks"] == {"queued": 1}


def test_false_parent_marker(tmp_path):
    from ecc.dashboard import discover

    (tmp_path / ".git").mkdir()
    child = tmp_path / "child"
    child.mkdir()
    assert discover(child, True) == child
