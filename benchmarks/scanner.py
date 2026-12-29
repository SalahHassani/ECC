"""Compare complete metadata refreshes with identical Git inputs."""

import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from ecc.index import update
from ecc.project import Project


def run() -> None:
    exe = Path("native/target/release/ecc-scan").resolve(strict=True)
    with tempfile.TemporaryDirectory() as temp:
        os.environ["XDG_STATE_HOME"] = temp + "/state"
        root = Path(temp) / "work"
        root.mkdir()
        os.chdir(root)
        subprocess.run(["git", "init", "-q"], check=True)
        for i in range(5000):
            sub = Path(f"src/group{i % 20}")
            sub.mkdir(parents=True, exist_ok=True)
            (sub / f"lib{i}.rs").write_text(f"fn item{i}() {{}}")
        p = Project(True)
        update(p)
        results: dict[str, list] = {"python": [], "rust": []}
        for i in range(10):
            for mode in list(results)[:: 1 if i % 2 else -1]:
                os.environ["ECC_SCANNER"] = str(exe) if mode == "rust" else ""
                start = time.perf_counter()
                report = update(p)
                assert report["scanner"] == mode and report["unchanged"] == 5000
                results[mode].append((time.perf_counter() - start) * 1000)
        p.db.close()
        for mode, values in results.items():
            print(mode, round(statistics.median(values), 2), "ms median")
        print("binary", exe.stat().st_size, "bytes")


if __name__ == "__main__":
    run()
