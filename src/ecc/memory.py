import json
import time
from pathlib import Path

from .context import estimate
from .index import changes, update
from .privacy import SENSITIVE
from .project import Project, revision
from .search import terms


def setup(p: Project) -> None:
    p.db.execute("""CREATE TABLE IF NOT EXISTS notes(
    id INTEGER PRIMARY KEY, category TEXT, topic TEXT, content TEXT, created INTEGER,
    branch TEXT, head TEXT, refs TEXT, source TEXT,
    UNIQUE(category,topic,content,branch,refs))""")


def snapshot(p: Project) -> dict:
    return dict(p.db.execute("SELECT path,digest FROM files"))


def add(
    p: Project,
    content: str,
    category: str = "decision",
    topic: str = "",
    files: list[str] | None = None,
    source: str = "manual",
) -> dict:
    if not content.strip() or SENSITIVE.search(" ".join([category, topic, content])):
        raise ValueError("Empty or sensitive note")
    state = revision()
    refs = snapshot(p) if category == "checkpoint" or files else {}
    if category != "checkpoint":
        if any(f not in refs for f in files or []):
            raise ValueError("Reference must be an indexed path")
        refs = {f: refs[f] for f in files or []}
    args = (
        category,
        topic,
        content,
        int(time.time()),
        state["branch"] or "",
        state["commit"],
        json.dumps(refs, sort_keys=True),
        source,
    )
    with p.db:
        cursor = p.db.execute(
            "INSERT OR IGNORE INTO notes(category,topic,content,created,branch,head,refs,source) VALUES(?,?,?,?,?,?,?,?)",
            args,
        )
    return {
        "added": cursor.rowcount,
        "id": cursor.lastrowid if cursor.rowcount else None,
    }


def records(p: Project, query: str = "", checkpoints: bool = False) -> list[dict]:
    setup(p)
    state = revision()
    current = snapshot(p) if checkpoints or has_references(p) else {}
    words = terms(query)
    found = []
    topics: dict[tuple, set] = {}
    for row in p.db.execute(
        "SELECT * FROM notes WHERE (category='checkpoint')=? ORDER BY id DESC",
        (checkpoints,),
    ):
        r = dict(row)
        refs = json.loads(r.pop("refs"))
        r["files"] = list(refs)
        r["changed"] = sorted(
            k
            for k in (refs.keys() | current.keys() if checkpoints else refs.keys())
            if refs.get(k) != current.get(k)
        )
        r["expired"] = (
            r["category"] != "decision"
            and time.time() - r["created"] > p.config["retention_days"] * 86400
        )
        r["stale"] = bool(
            r["changed"]
            or r["expired"]
            or r["branch"] != (state["branch"] or "")
            or (checkpoints and r["head"] != state["commit"])
        )
        key = (r["category"], r["topic"])
        if r["topic"] and not r["stale"]:
            topics.setdefault(key, set()).add(r["content"])
        r["score"] = sum(w in (r["topic"] + " " + r["content"]).lower() for w in words)
        if not query or r["score"]:
            found.append(r)
    for r in found:
        r["conflict"] = len(topics.get((r["category"], r["topic"]), set())) > 1
    return sorted(found, key=lambda r: -r["score"])


def has_references(p: Project) -> bool:
    return (
        p.db.execute(
            "SELECT 1 FROM notes WHERE category!='checkpoint' AND refs!='{}' LIMIT 1"
        ).fetchone()
        is not None
    )


def command(p: Project, a) -> dict:
    setup(p)
    if (
        a.command != "memory"
        or a.action == "add"
        or (a.action in {"list", "search", "export", "prune"} and has_references(p))
    ):
        update(p)
    if a.command == "checkpoint":
        data = {
            k: getattr(a, k)
            for k in (
                "objective",
                "done",
                "pending",
                "decision",
                "blocker",
                "tests",
                "next",
            )
        }
        data["working_changes"] = sorted(changes().intersection(snapshot(p)))
        return add(p, json.dumps(data, ensure_ascii=False), "checkpoint")
    if a.command in {"resume", "handoff"}:
        notes = records(p, checkpoints=True)
        if not notes:
            raise ValueError("No checkpoint available")
        latest = notes[0]
        data = json.loads(latest["content"])
        size = {"micro": 400, "standard": 1000, "detailed": 2000}[a.size]
        text = (
            "Checkpoint #"
            + str(latest["id"])
            + " | "
            + p.root.name
            + " | "
            + str(latest["head"] or "local")
            + " | "
            + latest["branch"]
        )
        if latest["stale"]:
            text += "\nSTALE — revalidate branch, commit and files before use"
        text += "\nObjective: " + data["objective"] + "\nNext: " + data["next"]
        omitted = []
        for key, value in {"changed_since": latest["changed"], **data}.items():
            if key in {"objective", "next"} or not value:
                continue
            block = "\n" + key + ": " + str(value)
            if estimate(text + block) <= size:
                text += block
            else:
                omitted.append(key)
        if omitted:
            text += "\nSee JSON for: " + ", ".join(omitted)
        return {
            "text": text,
            "checkpoint": latest,
            "current": revision(),
            "estimated_input": estimate(text),
        }
    if a.action == "add":
        return add(p, a.content, a.category, a.topic, a.file)
    if a.action == "delete":
        with p.db:
            return {
                "deleted": p.db.execute(
                    "DELETE FROM notes WHERE id=?", (a.id,)
                ).rowcount
            }
    if a.action == "import":
        raw = json.loads(Path(a.path).read_text())
        if not isinstance(raw, list) or not all(
            isinstance(s, str) and s.strip() and not SENSITIVE.search(s) for s in raw
        ):
            raise ValueError("Expected an array of safe note strings")
        return {
            "added": sum(
                add(p, s, "observation", source="import")["added"] for s in raw
            )
        }
    notes = records(p, getattr(a, "query", ""))
    if a.action == "export":
        return {
            "text": json.dumps(
                [r["content"] for r in notes if not r["stale"] and not r["conflict"]],
                ensure_ascii=False,
            )
        }
    if a.action == "prune":
        ids = [(r["id"],) for r in notes if r["expired"]]
        with p.db:
            if a.apply:
                p.db.executemany("DELETE FROM notes WHERE id=?", ids)
        return {"expired": len(ids), "applied": a.apply}
    return {"notes": notes}
