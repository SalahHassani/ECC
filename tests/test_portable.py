import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path


def test_portable_offline(tmp_path):
    root = Path(__file__).resolve().parents[1]
    build = root / "scripts" / "build_pyz.py"
    copies = [tmp_path / "one.pyz", tmp_path / "two.pyz"]
    for path in copies:
        subprocess.run(
            [sys.executable, "-I", "-S", build, "--output", path], check=True
        )
    assert copies[0].read_bytes() == copies[1].read_bytes()
    with zipfile.ZipFile(copies[0]) as archive:
        assert all(
            n == "__main__.py" or (n.startswith("ecc/") and n.endswith(".py"))
            for n in archive.namelist()
        )
    work = tmp_path / "work"
    work.mkdir()
    (work / "fixture.py").write_text("def example(): return 42")

    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "-S", copies[0], "--json", *args],
                cwd=work,
                env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "private")},
                timeout=15,
            )
        )

    assert cli("start")["files"] == 1
    assert cli("search", "example")["results"][0]["path"] == "fixture.py"
    assert cli("context", "explain example", "--dry-run")["recorded"] is False
