from pathlib import Path

import pytest

from ecc.context import package, usage


def test_budget(project):
    Path("AGENTS.md").write_text("Keep all tests")
    Path("api.py").write_text("def login(): pass")
    result = package(project, "fix login", 1)
    assert result["over_budget"] and "Keep all tests" in result["text"]
    assert result["omitted"] == [["api.py", "budget"]]
    with pytest.raises(ValueError):
        package(project, "fix login", 1, hard=True)
    project.config["session_limit"] = 1
    with pytest.raises(ValueError):
        package(project, "fix login")
    assert usage(project)["estimated_input"] == result["estimated_input"]


def test_relationships(project):
    Path("a.py").write_text("import helpers\ndef login(): pass")
    Path("helpers.py").write_text("x=2")
    Path("test_a.py").write_text("import a")
    Path("b.py").write_text(Path("a.py").read_text())
    first = package(project, "login")
    assert len(first["included"]) == 3
    assert first["omitted"] == [["b.py", "duplicate"]]
    assert package(project, "login", dry_run=True)["duplicate"]
    assert usage(project)["groups"][0]["packages"] == 1
    Path("a.py").write_text("def login(): return True")
    assert "return True" in package(project, "login")["text"]
