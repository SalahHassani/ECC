"""Run from the checkout with ECC installed. No provider calls."""

import argparse
import json
import os
import platform
import resource
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ecc.context import estimate, package
from ecc.index import update
from ecc.project import Project
from ecc.search import rank


def measure(fn, n=11):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        fn()
        times.append(round((time.perf_counter() - start) * 1000, 2))
    return {
        "median_ms": statistics.median(times),
        "p95_ms": sorted(times)[int(0.95 * n)],
    }


def run(count: int) -> dict:
    cpu = next(
        (
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        "unknown",
    )
    result = {
        "files": count,
        "cpu": cpu,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "ram_mib": os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2**20,
    }
    source = Path(__file__).resolve().parents[1] / "src/ecc"
    result["core_python_bytes"] = sum(f.stat().st_size for f in source.glob("*.py"))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["XDG_STATE_HOME"] = tmp + "/state"
        root = Path(tmp) / "project"
        root.mkdir()
        os.chdir(root)
        for i in range(count):
            (root / f"module{i}.py").write_text(
                f"def price_{i}(subtotal, rate):\n    return subtotal * rate\n"
            )
        target = root / f"module{count // 2}.py"
        query = f"price_{count // 2}"

        def cli(*args):
            subprocess.run(
                [sys.executable, "-m", "ecc", *args],
                check=True,
                stdout=subprocess.DEVNULL,
            )

        result["first_version"] = measure(lambda: cli("--version"), 1)
        result["version"] = measure(lambda: cli("--version"))
        p = Project(True)
        result["initial_index"] = measure(lambda: update(p), 1)
        result["unchanged"] = measure(lambda: update(p))
        target.write_text(target.read_text() + "# changed\n")
        result["one_edit"] = measure(lambda: update(p), 1)
        result["warm_query"] = measure(lambda: rank(p, query))
        result["end_to_end_search"] = measure(lambda: cli("search", query))
        result["context"] = measure(lambda: package(p, query, dry_run=True))
        result["top1_hits"] = sum(
            rank(p, f"price_{i}")[0]["path"] == f"module{i}.py"
            for i in range(0, count, max(1, count // 10))
        )
        result["queries"] = len(range(0, count, max(1, count // 10)))
        result["estimated_package"] = package(p, query, dry_run=True)["estimated_input"]
        result["estimated_all_source"] = estimate(
            "".join(f.read_text() for f in root.glob("*.py"))
        )
        result["db_bytes"] = (p.home / "state.sqlite").stat().st_size
        result["peak_driver_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        p.db.close()
        os.chdir(Path(__file__).resolve().parents[1])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", type=int, default=1000)
    args = parser.parse_args()
    if args.files < 1:
        parser.error("Use a positive file count")
    print(json.dumps(run(args.files), indent=2))
