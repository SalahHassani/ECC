import ast
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

from .privacy import SENSITIVE
from .project import Project, git
from .safety import read_source
from .scanner import inventory

LANG = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".md": "Markdown",
    ".toml": "TOML",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".txt": "Text",
    ".mjs": "JavaScript",
    ".rs": "Rust",
    ".go": "Go",
    ".css": "CSS",
    ".html": "HTML",
}
DECL = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:class|function|const|interface|type|def|fn|func)\s+(\w+)"
)
IMPORT = re.compile(r"""(?:from\s+|require\(|import\s+)['"]([^'"]+)""")


def analyze(path: Path, body: str) -> tuple[list, list]:
    symbols = []
    imports: list[str] = []
    if path.suffix == ".py":
        try:
            for node in ast.walk(ast.parse(body)):
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    symbols.append([node.name, node.lineno, node.end_lineno])
                elif isinstance(node, ast.Import):
                    imports.extend(n.name for n in node.names)
                elif isinstance(node, ast.ImportFrom):
                    imports.extend(
                        [node.module] if node.module else [n.name for n in node.names]
                    )
            return symbols, imports
        except (SyntaxError, ValueError, RecursionError):
            pass
    for i, line in enumerate(body.splitlines(), 1):
        if path.suffix == ".rs":
            line = re.sub(r"^\s*pub(?:\([^)]*\))?\s+", "", line)
            if link := re.match(r"\s*(?:mod|use)\s+([\w:]+)", line):
                imports.extend(
                    part
                    for part in link[1].split("::")
                    if part not in {"crate", "self", "super", ""}
                )
            if item := re.match(r"\s*(?:struct|trait|enum|mod)\s+(\w+)", line):
                symbols.append([item[1], i, i])
        if match := DECL.match(line):
            symbols.append([match[1], i, i])
        if dep := IMPORT.search(line):
            imports.append(dep[1])
    return symbols, imports


def schema(db: sqlite3.Connection) -> bool:
    db.execute("""CREATE TABLE IF NOT EXISTS files(
        path TEXT PRIMARY KEY,stamp TEXT,digest TEXT,language TEXT,
        symbols TEXT,imports TEXT,body TEXT)""")
    db.execute(
        "CREATE TABLE IF NOT EXISTS definitions(name TEXT,path TEXT,PRIMARY KEY(path,name))"
    )
    db.execute("CREATE INDEX IF NOT EXISTS symbol_names ON definitions(name)")
    try:
        db.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(path,body)"
        )
    except sqlite3.OperationalError as exc:
        if "no such module" not in str(exc):
            raise
        return False
    return True


def update(p: Project, rebuild: bool = False) -> dict:
    db = p.db
    fts = schema(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = dict(db.execute("SELECT path,stamp FROM files"))
        count = unchanged = 0
        scanner, entries = inventory(p, LANG)
        for path, metadata in entries:
            if metadata == "-" or int(metadata.split(":")[1]) > p.config["max_bytes"]:
                continue
            suffix = path.suffix.lower()
            name = path.as_posix()
            stamp = f"v4:{int(fts)}:{metadata}"
            if not rebuild and old.get(name) == stamp:
                unchanged += 1
                del old[name]
                continue
            raw = read_source(path, metadata, p.config["max_bytes"])
            if raw is None or b"\0" in raw:
                continue
            try:
                body = raw.decode()
            except UnicodeDecodeError:
                continue
            if SENSITIVE.search(body):
                continue
            digest = hashlib.sha256(raw).hexdigest()
            symbols, imports = analyze(path, body)
            db.execute("DELETE FROM definitions WHERE path=?", (name,))
            db.executemany(
                "INSERT OR IGNORE INTO definitions VALUES (?,?)",
                ((symbol[0].lower(), name) for symbol in symbols),
            )
            if fts and name in old:
                db.execute(
                    "DELETE FROM search_index WHERE rowid=(SELECT rowid FROM files WHERE path=?)",
                    (name,),
                )
            cursor = db.execute(
                "INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?)",
                (
                    name,
                    stamp,
                    digest,
                    LANG[suffix],
                    json.dumps(symbols),
                    json.dumps(imports),
                    body,
                ),
            )
            if fts:
                db.execute(
                    "INSERT INTO search_index(rowid,path,body) VALUES(?,?,?)",
                    (cursor.lastrowid, name, body),
                )
            count += 1
            old.pop(name, None)
        for name in old:
            db.execute("DELETE FROM definitions WHERE path=?", (name,))
            if fts:
                db.execute(
                    "DELETE FROM search_index WHERE rowid=(SELECT rowid FROM files WHERE path=?)",
                    (name,),
                )
            db.execute("DELETE FROM files WHERE path=?", (name,))
    return {
        "scanner": scanner,
        "indexed": count,
        "unchanged": unchanged,
        "removed": len(old),
        "backend": "fts5" if fts else "scan",
    }


def changes() -> set[str]:
    return set(
        filter(
            None,
            (
                (
                    git(
                        "diff",
                        "--no-ext-diff",
                        "--no-textconv",
                        "--name-only",
                        "-z",
                        "HEAD",
                    )
                    or git("ls-files", "-m", "-z")
                    or ""
                )
                + "\0"
                + (git("ls-files", "--others", "--exclude-standard", "-z") or "")
            ).split("\0"),
        )
    )


def is_test(path: str) -> bool:
    return bool(re.search(r"(^|/)(tests?/|test_)|[._](test|spec)\.|_test\.", path))


def overview(p: Project) -> dict:
    rows = p.db.execute(
        "SELECT path,language,imports FROM files ORDER BY path"
    ).fetchall()
    paths = [r["path"] for r in rows]
    deps = {d.split(".")[0] for r in rows for d in json.loads(r["imports"])}
    return {
        "languages": dict(Counter(r["language"] for r in rows)),
        "framework_hints": sorted(
            deps & {"react", "vue", "django", "flask", "fastapi", "pytest", "next"}
        ),
        "manifests": [
            n
            for n in paths
            if Path(n).name
            in {
                "pyproject.toml",
                "package.json",
                "requirements.txt",
                "Cargo.toml",
                "go.mod",
            }
        ],
        "entry_points": [
            n
            for n in paths
            if Path(n).stem in {"main", "__main__", "index", "app", "server"}
        ],
        "tests": [n for n in paths if is_test(n)],
        "changed": sorted(changes().intersection(paths)),
        "files": paths,
    }
