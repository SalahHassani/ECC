"""Export plain UTF-8 prompts. Provider processes remain under user control."""

import json
import re
import shutil
from pathlib import Path

from .project import Project

COMMANDS = {
    "codex": ["codex", "exec", "Answer the supplied task using the reviewed context."],
    "claude": ["claude", "-p", "Answer the supplied task using the reviewed context."],
    "generic": [],
}


def capabilities() -> dict:
    return {
        name: {
            "executable": shutil.which(cmd[0]) if cmd else None,
            "stdin_example": cmd,
            "format": "plain text",
            "live_tested": False,
            "automatic_reporting": False,
        }
        for name, cmd in COMMANDS.items()
    }


def measured(p: Project, session: str | None = None, path: str | None = None) -> dict:
    p.db.execute("""CREATE TABLE IF NOT EXISTS reported(
        event TEXT PRIMARY KEY,provider TEXT,session TEXT,task TEXT,
        input INTEGER,output INTEGER,cached INTEGER,tool INTEGER,agent INTEGER)""")
    if path:
        data = json.loads(Path(path).read_text())
        labels = ["event", "provider", "session", "task"]
        metrics = ["input", "output", "cached", "tool", "agent"]
        if not isinstance(data, dict) or set(data) - set(labels + metrics):
            raise ValueError("Expected a single normalized usage event")
        for key in labels:
            if not isinstance(data.get(key), str) or not re.fullmatch(
                r"[a-zA-Z0-9._-]{1,80}", data[key]
            ):
                raise ValueError("Use simple identifiers for " + key)
        for key in metrics:
            number = data.get(key)
            if number is None and key not in {"input", "output"}:
                continue
            if type(number) is not int or not 0 <= number <= 10**12:
                raise ValueError("Invalid reported count for " + key)
        if (data.get("cached") or 0) > data["input"]:
            raise ValueError("Cached count exceeds input")
        with p.db:
            p.db.execute(
                "INSERT INTO reported VALUES(?,?,?,?,?,?,?,?,?)",
                tuple(data.get(k) for k in labels + metrics),
            )
    rows = p.db.execute(
        """SELECT provider,session,task,count(*) AS events,sum(input) AS input,
        sum(output) AS output,CASE WHEN count(cached)=count(*) THEN sum(cached) END AS cached,
        CASE WHEN count(cached)=count(*) THEN sum(input-cached) END AS uncached,
        CASE WHEN count(tool)=count(*) THEN sum(tool) END AS tool,
        CASE WHEN count(agent)=count(*) THEN sum(agent) END AS agent
        FROM reported WHERE ? IS NULL OR session=? GROUP BY provider,session,task""",
        (session, session),
    )
    return {"reported": [dict(r) for r in rows]}
