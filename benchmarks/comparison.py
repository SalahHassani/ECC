"""Measure two locally built distributions on Linux. See comparison.md for setup."""

import argparse
import json
import os
import statistics
import subprocess
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path


def measure(original: Path, cli: Path, memory: bool = False) -> dict:
    samples: dict[str, list] = {"upstream": [], "local": []}
    with tempfile.TemporaryDirectory() as home:
        env = {"HOME": home, "PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"}
        commands = {
            "upstream": [
                "node",
                str(original / "scripts/ecc.js"),
                "--help",
            ],
            "local": [str(cli), "--help"],
        }
        if memory:
            upstream = ["node", str(original / "scripts/memory.js")]
            env["XDG_STATE_HOME"] = str(Path(home) / "state")

            def seed(cmd, body=None):
                subprocess.run(
                    cmd,
                    cwd=home,
                    env=env,
                    input=body,
                    check=True,
                    timeout=15,
                    stdout=subprocess.DEVNULL,
                )

            seed(["git", "init", "-q"])
            seed([cli, "init"])
            seed([*upstream, "init", "--scope", "project"])
            for index in range(20):
                body = f"Decision marker{index:03d} uses a queue."
                seed(
                    [
                        *upstream,
                        "save",
                        "--scope",
                        "project",
                        "--title",
                        f"Decision {index}",
                        "--stdin",
                    ],
                    body.encode(),
                )
                seed([cli, "memory", "add", body])
            commands = {
                "upstream": [
                    *upstream,
                    "search",
                    "marker017",
                    "--scope",
                    "project",
                    "--json",
                ],
                "local": [str(cli), "--json", "memory", "search", "marker017"],
            }
        rss = Path(home) / "rss"
        for i in range(22):
            for name in list(commands) if i % 2 else list(reversed(commands)):
                start = time.perf_counter()
                output = subprocess.run(
                    ["/usr/bin/time", "-f", "%M", "-o", str(rss), *commands[name]],
                    cwd=home,
                    env=env,
                    check=True,
                    timeout=15,
                    stdout=subprocess.PIPE,
                )
                ms = (time.perf_counter() - start) * 1000
                if memory:
                    data = json.loads(output.stdout)
                    rows = data["results" if name == "upstream" else "notes"]
                    if len(rows) != 1 or "marker017" not in json.dumps(rows[0]):
                        raise RuntimeError("Expected exactly the matching note")
                elif b"usage:" not in output.stdout.lower():
                    raise RuntimeError("Unexpected CLI output")
                if i:
                    samples[name].append((ms, int(rss.read_text())))
    return {
        name: {
            "median_ms": round(statistics.median(t for t, _ in times), 2),
            "p95_ms": round(sorted(t for t, _ in times)[19], 2),
            "median_peak_kib": statistics.median(m for _, m in times),
        }
        for name, times in samples.items()
    }


def sizes(paths: list[int], archive: Path) -> dict:
    return {
        "files": len(paths),
        "unpacked_bytes": sum(paths),
        "archive_bytes": archive.stat().st_size,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("original", "tgz", "wheel", "cli"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.wheel) as wheel:
        local = sizes(
            [i.file_size for i in wheel.infolist() if not i.is_dir()], args.wheel
        )
    with tarfile.open(args.tgz) as tar:
        upstream = sizes([i.size for i in tar if i.isfile()], args.tgz)
    print(
        json.dumps(
            {
                "packages": {"upstream": upstream, "local": local},
                "memory_search": measure(
                    args.original.resolve(), args.cli.absolute(), True
                ),
                "help": measure(args.original.resolve(), args.cli.absolute()),
            },
            indent=2,
        )
    )
