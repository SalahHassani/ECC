import json
from pathlib import Path

from ecc.cli import main
from ecc.workflow import route


def test_route(project):
    assert route(project, "fix failing test")["role"] == "debugger"
    assert route(project, "fix failing test", "docs")["reason"] == "manual"
    (project.home / "skills.toml").write_text(
        '[sql]\nrole="reviewer"\nkeywords="database"\ninstruction="Check schemas."'
    )
    assert route(project, "database")["skill"] == "sql"


def test_preview(project, capsys):
    Path("test_example.py").write_text("def test_ok(): assert True")
    assert main(["verify", "--full"]) == 0
    assert not json.loads(capsys.readouterr().out)["executed"]
    assert main(["verify", "--full", "--run"]) == 0
    assert json.loads(capsys.readouterr().out)["counts"]["passed"] == 1
    Path("test_example.py").write_text("def test_bad(): assert False")
    assert main(["verify", "--full", "--run"]) == 1
    assert json.loads(capsys.readouterr().out)["counts"]["failed"] == 1


def test_nested_cargo(project, capsys):
    Path("native").mkdir()
    Path("native/Cargo.toml").write_text("[package]")
    assert main(["verify", "--check", "cargo"]) == 0
    assert "native/Cargo.toml" in json.loads(capsys.readouterr().out)["argv"]
    Path("other").mkdir()
    Path("other/Cargo.toml").touch()
    assert main(["verify", "--check", "cargo"]) == 1
    assert main(["verify", "--check", "clippy", "--manifest", "native/Cargo.toml"]) == 0
    assert main(["verify", "--check", "cargo", "--manifest", "../Cargo.toml"]) == 1
