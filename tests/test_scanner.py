import subprocess
from pathlib import Path

import pytest

from ecc.index import update

BINARY = Path(__file__).resolve().parents[1] / "native/target/release/ecc-scan"


def test_missing_scanner(project, monkeypatch):
    monkeypatch.setenv("ECC_SCANNER", "/missing/exe")
    Path("a.rs").write_text("fn main() {}")
    assert update(project)["scanner"] == "python"


@pytest.mark.skipif(not BINARY.exists(), reason="Build optional Rust binary first")
def test_scanner_parity(project, monkeypatch, tmp_path):
    subprocess.run(["git", "init", "-q"], check=True)
    Path("a").mkdir()
    Path("a/é.rs").write_text("fn example() {}")
    Path("b.rs").symlink_to("a/é.rs")
    Path("private.env.py").touch()
    subprocess.run(["git", "add", "a"], check=True)
    monkeypatch.delenv("ECC_SCANNER", raising=False)
    assert update(project)["indexed"] == 1
    monkeypatch.setenv("ECC_SCANNER", str(BINARY))
    report = update(project)
    assert report["scanner"] == "rust" and report["unchanged"] == 1
    Path("a/é.rs").write_text("fn changed() {}")
    assert update(project)["indexed"] == 1
    Path("a").rename(tmp_path / "outside")
    Path("a").symlink_to(tmp_path / "outside")
    assert update(project)["removed"] == 1
