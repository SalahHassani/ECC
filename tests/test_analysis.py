import subprocess
from argparse import Namespace
from pathlib import Path

from ecc.analysis import analyze
from ecc.workflow import verify


def test_transitive(project):
    subprocess.run(["git", "init", "-q"], check=True)
    for file, body in {
        "store.py": "import service",
        "service.py": "import store",
        "test_orders.py": "from service import run",
        "extra.py": "pass",
    }.items():
        Path(file).write_text(body)
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.org",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    Path("store.py").write_text("import service\nx=1")
    out = analyze(project, "impact")
    assert out["roots"] == ["store.py"] and out["via"]["test_orders.py"] == "service.py"
    assert (
        verify(project, Namespace(check="tests", full=False, run=False))["argv"][-1]
        == "test_orders.py"
    )
    assert analyze(project, "gaps")["without_test_links"] == ["extra.py"]


def test_rust(project):
    Path("lib.rs").write_text("pub mod parser;")
    Path("parser.rs").write_text("pub fn parse() {}")
    Path("copy.rs").write_text("pub fn parse() {}")
    assert analyze(project, "impact", ["parser.rs"])["affected"] == ["lib.rs"]
    assert analyze(project, "duplicates")["duplicates"] == [["copy.rs", "parser.rs"]]
    assert (
        project.db.execute(
            "SELECT count(*) FROM definitions WHERE name='parse'"
        ).fetchone()[0]
        == 2
    )
