from concurrent.futures import ThreadPoolExecutor

import pytest

from ecc import board
from ecc.project import Project


@pytest.fixture
def p(project):
    board.setup(project)
    return project


def test_assignment_dependencies_and_ownership(p):
    board.enqueue(p, "build module", files=["src"], assigned="alice")
    board.enqueue(p, "fix module", files=["src/main.py"])
    board.enqueue(p, "run tests", needs=[1])
    assert not board.claim(p, "bob", 1)
    assert board.claim(p, "alice", 1)["attempt"] == 1
    assert not board.claim(p, "bob")
    assert board.inspect(p, 2)["blocked_by"] == [1]
    with pytest.raises(ValueError):
        board.transition(p, 1, "finish", "bob", 1, "incorrect")
    board.transition(p, 1, "note", "alice", 1, "in progress")
    board.transition(p, 1, "finish", "alice", 1, "changed code")
    assert board.claim(p, "bob", 3)["inputs"] == {"1": "changed code"}
    assert board.claim(p, "carol")["id"] == 2
    assert len(board.inspect(p, 1)["events"]) == 4


def test_expiration(p, monkeypatch):
    board.enqueue(p, "repair")
    now = 1000
    monkeypatch.setattr(board.time, "time", lambda: now)
    board.claim(p, "bob", lease=5)
    now += 5
    assert board.claim(p, "bob")["attempt"] == 2
    with pytest.raises(ValueError):
        board.transition(p, 1, "finish", "bob", 1, "late")
    board.transition(p, 1, "fail", "bob", 2, "broken")
    board.transition(p, 1, "retry")
    assert board.claim(p, "bob")["attempt"] == 3
    board.transition(p, 1, "cancel")
    with pytest.raises(ValueError):
        board.transition(p, 1, "finish", "bob", 3, "late")


def test_race(p):
    board.enqueue(p, "one")

    def compete(i):
        other = Project()
        try:
            return board.claim(other, str(i))
        finally:
            other.db.close()

    with ThreadPoolExecutor(4) as pool:
        assert sum(bool(t) for t in pool.map(compete, range(8))) == 1


def test_bad_jobs(p):
    for options in (
        {"needs": [1]},
        {"files": ["../x"]},
        {"files": [".env"]},
        {"assigned": "bad id"},
    ):
        with pytest.raises(ValueError):
            board.enqueue(p, "test", **options)
    with pytest.raises(ValueError):
        board.enqueue(p, "password = private")


def test_gate(p):
    from pathlib import Path

    from ecc.cli import main

    Path("test_result.py").write_text("def test_bad(): assert False")
    board.enqueue(p, "Check changes", "pytest")
    board.enqueue(p, "Publish results", needs=[1])
    board.claim(p, "ci")
    with pytest.raises(ValueError):
        board.transition(p, 1, "finish", "ci", 1, "trust me")
    assert main(["task", "verify", "1", "ci", "1"]) == 0
    assert board.get(p, 1)["state"] == "running"
    assert main(["task", "verify", "1", "ci", "1", "--run"]) == 1
    assert not board.claim(p, "other")
    board.transition(p, 1, "retry")
    board.claim(p, "ci")
    Path("test_result.py").write_text("def test_ok(): assert True")
    assert main(["task", "verify", "1", "ci", "2", "--run"]) == 0
    assert '"passed": 1' in board.claim(p, "other")["inputs"]["1"]


def test_gate_invalidates_on_edit(p):
    from pathlib import Path

    from ecc.cli import main

    Path("test_ok.py").write_text("def test_example(): pass")
    board.enqueue(p, "Check", "pytest")
    board.enqueue(p, "Release", needs=[1])
    board.claim(p, "ci")
    assert main(["task", "verify", "1", "ci", "1", "--run"]) == 0
    Path("new.py").write_text("value = 1")
    assert not board.claim(p, "reviewer", job=2)
    assert board.inspect(p, 1)["events"][-1]["event"] == "stale"
    assert board.inspect(p)["tasks"][1]["blocked_by"] == [1]
    assert board.get(p, 1)["state"] == "failed"


def test_gate_rejects_mid_run_changes(p):
    from pathlib import Path

    from ecc.cli import main

    Path("test_change.py").write_text(
        "def test_change():\n    open('generated.py','w').close()"
    )
    board.enqueue(p, "Check", "pytest")
    board.claim(p, "ci")
    assert main(["task", "verify", "1", "ci", "1", "--run"]) == 1
    assert "changed during verification" in board.get(p, 1)["result"]
