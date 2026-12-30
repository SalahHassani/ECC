"""Conservative file-level dependency analysis over the existing index."""

import json
from collections import defaultdict, deque
from pathlib import PurePosixPath

from .index import changes, is_test, update
from .project import Project


def module_key(path: str) -> str:
    return PurePosixPath(path).stem


def graph(p: Project) -> tuple[set[str], dict[str, set[str]]]:
    modules: dict[str, set[str]] = defaultdict(set)
    rows = dict(p.db.execute("SELECT path,imports FROM files ORDER BY path"))
    for path in rows:
        modules[module_key(path)].add(path)
    consumers: dict[str, set[str]] = defaultdict(set)
    for path, raw in rows.items():
        for dep in json.loads(raw):
            part = dep.replace("::", "/").rsplit("/", 1)[-1]
            if part.endswith((".ts", ".tsx", ".jsx", ".js", ".rs", ".py")):
                part = module_key(part)
            else:
                part = part.split(".")[-1]
            for source in modules.get(part, ()):
                if source != path:
                    consumers[source].add(path)
        if is_test(path):
            stem = (
                module_key(path)
                .removeprefix("test_")
                .removesuffix("_test")
                .removesuffix(".spec")
                .removesuffix(".test")
            )
            for source in modules.get(stem, ()):
                if source != path and not is_test(source):
                    consumers[source].add(path)
    return set(rows), consumers


def reachable(roots: set[str], edges: dict[str, set[str]]) -> dict[str, str | None]:
    queue = deque(sorted(roots))
    parent: dict[str, str | None] = dict.fromkeys(queue)
    while queue:
        node = queue.popleft()
        for other in sorted(edges.get(node, ())):
            if other not in parent:
                parent[other] = node
                queue.append(other)
    return parent


def impact(p: Project, paths: list[str] | None = None) -> dict:
    files, edges = graph(p)
    roots = set(paths) if paths else changes() & files
    if roots - files:
        raise ValueError("Impact needs indexed project-relative files")
    parent = reachable(roots, edges)
    return {
        "roots": sorted(roots),
        "affected": sorted(parent.keys() - roots),
        "tests": sorted(f for f in parent if is_test(f)),
        "via": parent,
    }


def analyze(
    p: Project, action: str, paths: list[str] | None = None, *, refresh: bool = True
) -> dict:
    if refresh:
        update(p)
    if action == "impact":
        return impact(p, paths)
    if action == "duplicates":
        groups: dict[str, list] = defaultdict(list)
        for digest, path in p.db.execute(
            "SELECT digest,path FROM files WHERE length(body)>0 ORDER BY path"
        ):
            groups[digest].append(path)
        return {"duplicates": [g for g in groups.values() if len(g) > 1]}
    if action == "gaps":
        return {"without_test_links": sorted(without_test_links(p))}
    raise ValueError("Unknown analysis")


def without_test_links(p: Project) -> set[str]:
    files, edges = graph(p)
    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in edges.items():
        for consumer in targets:
            reverse[consumer].add(source)
    linked = reachable({f for f in files if is_test(f)}, reverse)
    return {
        f
        for f in files - linked.keys()
        if f.endswith((".py", ".js", ".ts", ".tsx", ".jsx", ".rs"))
    }
