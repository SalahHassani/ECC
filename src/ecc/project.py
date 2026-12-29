import hashlib
import os
import shutil
import sqlite3
import subprocess
import tomllib
from pathlib import Path

DEFAULT = """profile = "balanced"
max_bytes = 512000
exclude = []
session_limit = 0
retention_days = 90
verify_timeout = 120
refresh_after_verify = false
"""
PROFILES = {"economy": 1200, "balanced": 4000, "deep": 10000}


def storage(root: Path) -> Path:
    base = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
    if not base.is_absolute():
        raise ValueError("Use an absolute XDG_STATE_HOME")
    return base / "ecc" / hashlib.sha256(os.fsencode(root)).hexdigest()


def git(*args: str) -> str | None:
    if not shutil.which("git"):
        return None
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args],
        check=False,
        capture_output=True,
        timeout=30,
    )
    return None if result.returncode else os.fsdecode(result.stdout).rstrip("\n")


def revision() -> dict:
    return {
        "branch": git("branch", "--show-current"),
        "commit": git("rev-parse", "--verify", "HEAD"),
    }


class Project:
    def __init__(self, init: bool = False):
        self.root = Path.cwd()
        self.home = storage(self.root)
        self.config_path = self.home / "config.toml"
        if init:
            self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not self.config_path.exists():
                with self.config_path.open("x") as f:
                    f.write(DEFAULT)
        if not self.config_path.is_file():
            raise ValueError("Run ecc init in the project root first")
        self.config = tomllib.loads(DEFAULT)
        loaded = tomllib.loads(self.config_path.read_text())
        for key, value in loaded.items():
            if key not in self.config or type(value) is not type(self.config[key]):
                raise ValueError(f"Unknown or invalid setting: {key}")
            if type(value) is int and value < (0 if key == "session_limit" else 1):
                raise ValueError(f"Invalid limit: {key}")
            self.config[key] = value
        if self.config["profile"] not in PROFILES or not all(
            isinstance(s, str) for s in self.config["exclude"]
        ):
            raise ValueError("Invalid profile or exclude patterns")
        self.db = sqlite3.connect(self.home / "state.sqlite", timeout=10)
        self.db.row_factory = sqlite3.Row
        if self.db.execute("PRAGMA user_version").fetchone()[0] > 1:
            self.db.close()
            raise ValueError("Database requires a newer ECC")
        self.db.execute("PRAGMA user_version=1")

    def status(self) -> dict:
        return {
            "root": str(self.root),
            "config": str(self.config_path),
            "sqlite": sqlite3.sqlite_version,
            "git": shutil.which("git"),
            **revision(),
            "integrity": self.db.execute("pragma quick_check").fetchone()[0],
        }
