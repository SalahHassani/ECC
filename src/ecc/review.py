"""Offline working-tree summaries. Never emit matched credentials or diff bodies."""

from collections import Counter
from pathlib import Path

from .analysis import impact
from .index import LANG, update, working_tree
from .privacy import PRIVATE_NAME, SENSITIVE, candidates
from .project import Project, git
from .safety import read_source
from .scanner import python_stamp


def audit(p: Project, show_paths: bool = False, strict: bool = False) -> dict:
    counts: Counter[str] = Counter()
    findings: list[dict] = []

    def report(name: str, reason: str, line: int | None = None) -> None:
        counts[reason] += 1
        if show_paths:
            findings.append(
                {
                    "path": name
                    if name.isprintable() and not SENSITIVE.search(name)
                    else "[hidden]",
                    "reason": reason,
                    "line": line,
                }
            )

    tracked = git("ls-files", "--cached", "-z")
    if tracked is None and (p.root / ".git").exists():
        raise ValueError("Cannot check Git tracking status")
    for name in sorted(set((tracked or "").split("\0")) - {""}):
        if any(
            PRIVATE_NAME.match(part)
            or part.lower() in {".ssh", ".aws", ".gnupg", ".kube"}
            for part in Path(name).parts
        ):
            report(name, "tracked sensitive filename")
    scanned = skipped = 0
    for path in candidates(p):
        if path.suffix.lower() not in LANG:
            skipped += 1
            continue
        metadata = python_stamp(path)
        if metadata == "-" or int(metadata.split(":")[1]) > p.config["max_bytes"]:
            skipped += 1
            continue
        raw = read_source(path, metadata, p.config["max_bytes"])
        if raw is None or b"\0" in raw:
            skipped += 1
            continue
        try:
            text = raw.decode()
        except UnicodeDecodeError:
            skipped += 1
            continue
        scanned += 1
        match = SENSITIVE.search(text)
        if match:
            report(
                path.as_posix(),
                "possible credential",
                1 + text.count("\n", 0, match.start()),
            )
    total = sum(counts.values())
    lines = [
        f"Privacy audit  ·  {scanned} text files checked  ·  {total} flagged",
        f"Skipped {skipped} candidates. Ignored and excluded content was not scanned.",
    ]
    lines.extend(f"  {n} × {reason}" for reason, n in counts.items())
    if total and not show_paths:
        lines.append("Use ecc audit --paths locally to locate findings.")
    for item in findings:
        location = item["path"] + (f":{item['line']}" if item["line"] else "")
        lines.append(f"  {location}  ·  {item['reason']}")
    return {
        "text": "\n".join(lines),
        "scanned": scanned,
        "skipped": skipped,
        "counts": dict(counts),
        "findings": findings,
        "exit_code": 1 if strict and total else 0,
    }


def review(p: Project) -> dict:
    status = working_tree()
    if status is None:
        raise ValueError(
            "Review needs a Git checkout. Use ecc map for other directories."
        )
    update(p)
    indexed = {row[0] for row in p.db.execute("SELECT path FROM files")}
    rows = []
    hidden = 0
    for name, flags in status.items():
        if name not in indexed:
            hidden += 1
            continue
        rows.append({"path": name, "status": flags})
    roots = [r["path"] for r in rows]
    graph = impact(p, roots) if roots else {"tests": [], "affected": [], "via": {}}
    tests = set(graph["tests"])
    # Follow every edge for coverage hints, including paths shared by multiple edits.
    from .analysis import without_test_links

    gaps = sorted(without_test_links(p).intersection(roots)) if roots else []
    lines = [f"Working tree  ·  {len(rows)} indexed changes  ·  {hidden} omitted"]
    if rows:
        lines.extend(f"  {r['status']}  {r['path']}" for r in rows[:30])
        if len(rows) > 30:
            lines.append("  … use --json for all paths")
        lines.append(f"Potential consumers  {len(graph['affected'])}")
        lines.append(f"Related tests        {len(tests)}")
        lines.extend(f"  {name}" for name in sorted(tests)[:10])
        if gaps:
            lines.append("No detected test link for " + ", ".join(gaps[:10]))
        if any(t.endswith(".py") for t in tests):
            lines.append("Preview affected Python tests with ecc verify.")
    if hidden:
        lines.append("Deleted, excluded or unindexed changes need separate review.")
    if not rows and not hidden:
        lines.append("No changes reported by Git.")
    return {
        "text": "\n".join(lines),
        "changes": rows,
        "omitted": hidden,
        "affected": graph["affected"],
        "tests": sorted(tests),
        "without_test_links": gaps,
    }
