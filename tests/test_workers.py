import json
import sys
from pathlib import Path

import pytest

from ecc import board
from ecc.cli import main


@pytest.fixture
def p(project, monkeypatch):
    board.setup(project)
    monkeypatch.delenv("ECC_WORKER_ACTIVE", raising=False)
    return project


def test_team(p):
    Path("maths.py").write_text("def add(x,y): return x+y")
    Path("test_maths.py").write_text("import maths")
    assert main(["team", "Review maths", "--file", "maths.py"]) == 0
    assert main(["work"]) == 0
    assert board.get(p, 1)["attempt"] == 0
    assert main(["work", "--jobs", "3", "--run"]) == 0
    assert all(t["state"] == "done" for t in board.inspect(p)["tasks"])
    assert "test_maths.py" in board.get(p, 4)["result"]
    assert "Worker reports" in board.get(p, 4)["result"]
    assert main(["work", "--run"]) == 2


def test_failure_blocks(p):
    board.team(p, "Fix missing", ["missing.py"], 1000)
    assert main(["work", "--jobs", "2", "--run"]) == 1
    assert board.inspect(p, 4)["blocked_by"] == [1]
    assert board.get(p, 1)["state"] == "failed"


def test_team_atomic(p):
    with pytest.raises(ValueError):
        board.team(p, "sensitive password = x", [], 1000)
    assert not board.inspect(p)["tasks"]


def test_external_protocol(p, monkeypatch):
    cmd = [
        sys.executable,
        "-c",
        "import sys; s=sys.stdin.read(); print('match' if 'shared fact' in s else 'no')",
    ]
    (p.home / "workers.toml").write_text("[example]\nargv=" + json.dumps(cmd))
    board.enqueue(p, "collect")
    board.claim(p, "alex")
    board.transition(p, 1, "finish", "alex", 1, "shared fact")
    board.enqueue(p, "review", "assistant", needs=[1])
    assert main(["work", "--run"]) == 2
    assert main(["work", "--assistant", "example", "--run"]) == 1
    args = ["work", "--id", "2", "--assistant", "example"]
    assert main(args) == 0 and board.get(p, 2)["attempt"] == 0
    assert main([*args, "--run"]) == 0
    assert board.get(p, 2)["result"] == "match"
    monkeypatch.setenv("ECC_WORKER_ACTIVE", "1")
    assert main(["work", "--run"]) == 1


def test_budget(p):
    board.enqueue(p, "review", "context", budget=1)
    assert main(["work", "--run"]) == 1
    assert "hard limit" in board.get(p, 1)["result"]


def test_focus_and_batch(p, monkeypatch):
    from ecc import workers

    calls = []
    original = workers.update

    def counted(p):
        calls.append(1)
        return original(p)

    monkeypatch.setattr(workers, "update", counted)
    Path("abc.py").write_text("def example(): pass")
    board.team(p, "Assess behavior", ["abc.py"], 2000)
    assert main(["work", "--run", "--jobs", "3"]) == 0
    assert "def example" in board.get(p, 4)["result"]
    assert calls == [1]


def test_reject_unsafe_assistant_output(p):
    cmd = [sys.executable, "-c", "print('pass'+'word = bad')"]
    (p.home / "workers.toml").write_text("[example]\nargv=" + json.dumps(cmd))
    board.enqueue(p, "review", "assistant")
    assert main(["work", "--id", "1", "--assistant", "example", "--run"]) == 1
    assert "bad" not in board.get(p, 1)["result"]


def test_private_environment_and_review(p, monkeypatch, capsys):
    monkeypatch.setenv("ECC_PRIVATE_TEST", "hidden")
    monkeypatch.setenv("ECC_ALLOWED_TEST", "visible")
    cmd = [
        sys.executable,
        "-c",
        "import sys,os,hashlib; print(os.getenv('ECC_PRIVATE_TEST'),os.getenv('ECC_ALLOWED_TEST'),hashlib.sha256(sys.stdin.buffer.read()).hexdigest())",
    ]
    (p.home / "workers.toml").write_text(
        '[example]\npass_env=["ECC_ALLOWED_TEST"]\nargv=' + json.dumps(cmd)
    )
    board.enqueue(p, "inspect", "assistant")
    args = ["--json", "work", "--id", "1", "--assistant", "example"]
    assert main(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert "Task\ninspect" in data["prompt"] and not data["executed"]
    assert "hidden" not in str(data) and "visible" not in str(data)
    assert main([*args, "--run", "--expect", data["prompt_sha256"]]) == 0
    assert board.get(p, 1)["result"] == f"None visible {data['prompt_sha256']}"


def test_preview_drift_stops_dispatch(p, capsys):
    cmd = [sys.executable, "-c", "open('ran','w').close()"]
    (p.home / "workers.toml").write_text("[example]\nargv=" + json.dumps(cmd))
    Path("main.py").write_text("value=1")
    board.enqueue(p, "inspect", "assistant", files=["main.py"])
    args = ["--json", "work", "--id", "1", "--assistant", "example"]
    assert main(args) == 0
    data = json.loads(capsys.readouterr().out)
    Path("main.py").write_text("value=2")
    assert main([*args, "--run", "--expect", data["prompt_sha256"]]) == 1
    assert not Path("ran").exists()
    assert "changed since preview" in board.get(p, 1)["result"]
    assert p.db.execute("SELECT COUNT(*) FROM packages").fetchone()[0] == 0
