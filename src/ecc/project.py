import hashlib
import os
import shutil
import sqlite3
import subprocess
import tomllib
from pathlib import Path

from .safety import tool_environment, validate_state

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


def git_executable(start: Path) -> str | None:
    # Never choose a checkout-supplied git executable during automatic discovery.
    root = next(
        (folder for folder in (start, *start.parents) if (folder / ".git").exists()),
        start,
    )
    for folder in os.get_exec_path():
        if not Path(folder).is_absolute():
            continue
        exe = shutil.which("git", path=folder)
        if exe and not Path(exe).resolve().is_relative_to(root):
            return exe
    return None


def git(*args: str, cwd: Path | None = None) -> str | None:
    exe = git_executable(cwd or Path.cwd())
    if not exe:
        return None
    result = subprocess.run(
        [
            exe,
            "--no-optional-locks",
            "-c",
            "core.pager=cat",
            "-c",
            "core.untrackedCache=false",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        check=False,
        cwd=cwd,
        env={
            **tool_environment(("XDG_CONFIG_HOME",)),
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_NO_LAZY_FETCH": "1",
        },
        stdin=subprocess.DEVNULL,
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
        validate_state(self.root, self.home)
        if init:
            self.home.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.home.mkdir(mode=0o700, exist_ok=True)
            validate_state(self.root, self.home)
            if not self.config_path.exists():
                try:
                    fd = os.open(
                        self.config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                    )
                except FileExistsError:
                    pass
                else:
                    with os.fdopen(fd, "w") as f:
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
        db_path = self.home / "state.sqlite"
        if not db_path.exists():
            db_path.touch(mode=0o600, exist_ok=True)
        self.db = sqlite3.connect(db_path, timeout=10)
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.row_factory = sqlite3.Row
        if self.db.execute("PRAGMA user_version").fetchone()[0] > 1:
            self.db.close()
            raise ValueError("Database requires a newer ECC")
        if not self.db.execute("PRAGMA user_version").fetchone()[0]:
            self.db.execute("PRAGMA user_version=1")

    def status(self) -> dict:
        return {
            "root": str(self.root),
            "config": str(self.config_path),
            "sqlite": sqlite3.sqlite_version,
            "git": git_executable(self.root),
            **revision(),
            "integrity": self.db.execute("pragma quick_check").fetchone()[0],
        }
