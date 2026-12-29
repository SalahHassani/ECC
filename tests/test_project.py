import json

from ecc.cli import main


def test_init(project, capsys):
    assert main(["--json", "init"]) == 0
    assert json.loads(capsys.readouterr().out)["integrity"] == "ok"
    assert project.home.stat().st_mode & 0o077 == 0
    project.config_path.write_text("max_bytes = -1")
    assert main(["doctor"]) == 1


def test_invalid_database(project):
    project.db.execute("pragma user_version=99")
    assert main(["doctor"]) == 1
