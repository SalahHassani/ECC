import json
import re

from .index import changes, is_test, schema
from .project import Project

STOP = set(
    "a an and the or to for is in of fix add how what where do does this with please implement debug".split()
)


def terms(query: str) -> list[str]:
    return list(
        dict.fromkeys(
            t
            for t in re.findall(r"[^\W_]+(?:_[^\W_]+)*", query.lower())
            if t not in STOP
        )
    )[:24]


def rank(p: Project, query: str, limit: int = 12, expand: bool = False) -> list[dict]:
    words = terms(query)
    if not words:
        words = re.findall(r"\w+", query.lower())[:24]
        if not words:
            return []
    db = p.db
    changed = changes()
    if schema(db):
        expr = " OR ".join('"' + w + '"*' for w in words)
        # Only placeholder punctuation varies. All user terms are bound below.
        marks = ",".join("?" for _ in words)
        rows = db.execute(
            f"""WITH matches AS (
            SELECT rowid FROM search_index WHERE search_index MATCH ? ORDER BY rank LIMIT 250
            ) SELECT * FROM files WHERE rowid IN (SELECT rowid FROM matches)
            OR path IN (SELECT path FROM definitions WHERE name IN ({marks}))""",
            (expr, *words),
        )
    else:
        rows = db.execute("SELECT * FROM files")
    results = []
    for row in rows:
        path, body = row["path"], row["body"]
        lower = body.lower()
        hits = [w for w in words if w in path.lower() or w in lower]
        if not hits:
            continue
        symbols = json.loads(row["symbols"])
        exact = next((s for s in symbols if s[0].lower() in words), None)
        why = {"terms": len(hits) * 4}
        if exact:
            why["symbol"] = 30
        if any(w in path.lower() for w in hits):
            why["path"] = 12
        if path in changed:
            why["working_tree"] = 2
        lines = body.splitlines()
        line = (
            exact[1]
            if exact
            else next(
                (
                    i
                    for i, s in enumerate(lines, 1)
                    if any(w in s.lower() for w in hits)
                ),
                1,
            )
        )
        radius = 30 if expand else 6
        start = max(1, line - (1 if exact else radius))
        end = min(
            len(lines),
            exact[2] if exact and exact[2] > line and not expand else line + radius,
            line + radius * 2,
        )
        excerpt = "\n".join(lines[start - 1 : end])
        clipped = len(excerpt) > 8000 or bool(exact and exact[2] > end)
        results.append(
            {
                "path": path,
                "start": start,
                "end": end,
                "excerpt": excerpt[:8000],
                "partial": clipped,
                "reasons": why,
                "score": sum(why.values()),
                "imports": json.loads(row["imports"]),
                "test": is_test(path),
            }
        )
    results.sort(key=lambda r: (-r["score"], r["path"]))
    return results[:limit]
