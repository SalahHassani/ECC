import json
import sqlite3
from pathlib import Path

import pytest

from ecc.adapters import capabilities, measured


def test_missing(monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert capabilities()["codex"]["executable"] is None


def test_reporting(project):
    event = dict(
        event="e1",
        provider="generic",
        task="login",
        session="dev",
        input=100,
        output=5,
        cached=60,
    )
    path = Path("metrics.json")
    path.write_text(json.dumps(event))
    assert measured(project, path=str(path))["reported"][0]["uncached"] == 40
    with pytest.raises(sqlite3.IntegrityError):
        measured(project, path=str(path))
    path.write_text(json.dumps(dict(event, event="e2", cached=101)))
    with pytest.raises(ValueError):
        measured(project, path=str(path))
    assert len(measured(project)["reported"]) == 1
