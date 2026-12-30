import json
import subprocess
from pathlib import Path

from ecc.cli import main
from ecc.review import review


def git(*args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        check=True,
    )


def test_audit(project, capsys):
    git("init", "-q")
    Path(".env").write_text("private value")
    Path("app.py").write_text("# config\npassword = 'example-value'")
    Path("package-lock.json").write_text("{}")
    git("add", ".")
    assert main(["audit", "--strict", "--json"]) == 1
    raw = capsys.readouterr().out
    assert "example-value" not in raw and "app.py" not in raw and ".env" not in raw
    assert json.loads(raw)["counts"] == {
        "possible credential": 1,
        "tracked sensitive filename": 1,
    }
    assert main(["audit", "--paths"]) == 0
    text = capsys.readouterr().out
    assert "app.py:2" in text and "example-value" not in text
    assert not project.db.execute(
        "SELECT name FROM sqlite_master WHERE name='files'"
    ).fetchone()


def test_changes(project):
    git("init", "-q")
    Path("lib.py").write_text("initial")
    Path("test_api.py").write_text("import lib")
    Path("old.py").touch()
    git("add", ".")
    git("commit", "-qm", "fixture")
    assert review(project)["changes"] == []
    Path("lib.py").write_text("change")
    git("add", "lib.py")
    Path("old.py").unlink()
    Path("new app.py").touch()
    Path("private.py").write_text("api_key='hidden-value'")
    result = review(project)
    assert result["omitted"] == 2
    assert result["changes"] == [
        {"path": "lib.py", "status": "M "},
        {"path": "new app.py", "status": "??"},
    ]
    assert result["tests"] == ["test_api.py"] and result["without_test_links"] == [
        "new app.py"
    ]
    assert "private.py" not in str(result) and "hidden-value" not in str(result)


def test_review_without_git(project):
    assert main(["review"]) == 1
    assert main(["audit", "--strict"]) == 0


def test_staged_before_initial_commit(project):
    from ecc.index import changes

    git("init", "-q")
    Path("app.py").touch()
    git("add", "app.py")
    assert changes() == {"app.py"}
    assert review(project)["changes"] == [{"status": "A ", "path": "app.py"}]
