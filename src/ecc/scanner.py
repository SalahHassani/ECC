"""Portable stat and an opt-in Unix batch accelerator."""

import logging
import os
import re
import stat
import subprocess
from collections.abc import Iterator
from pathlib import Path

from .privacy import candidates
from .project import Project
from .safety import stamp, tool_environment


def python_stamp(path: Path) -> str:
    try:
        if any(parent.is_symlink() for parent in path.parents if parent != Path(".")):
            return "-"
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return "-"
    if not stat.S_ISREG(info.st_mode):
        return "-"
    return stamp(info)


def native_stamps(exe: str, paths: list[Path]) -> list[str]:
    if not Path(exe).is_absolute():
        raise ValueError("ECC_SCANNER requires an absolute path")
    data = "".join(f"{path.as_posix()}\n" for path in paths)
    output = subprocess.run(
        [exe],
        env=tool_environment(),
        input=data,
        encoding="utf-8",
        capture_output=True,
        timeout=30,
        check=True,
    )
    lines = output.stdout.splitlines()
    if (
        len(lines) != len(paths) + 1
        or lines[0] != "ecc-scan-v1"
        or not all(
            re.fullmatch(r"-|[0-9]+:[0-9]+:-?[0-9]+:-?[0-9]+", s) for s in lines[1:]
        )
    ):
        raise ValueError("Unexpected scanner protocol")
    return lines[1:]


def inventory(p: Project, languages: dict) -> tuple[str, Iterator]:
    paths: Iterator[Path] = (
        path for path in candidates(p) if path.suffix.lower() in languages
    )
    exe = os.environ.get("ECC_SCANNER")
    if exe:
        batch = list(paths)
        try:
            return "rust", zip(batch, native_stamps(exe, batch), strict=True)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            logging.getLogger(__name__).warning("Using Python scanner: %s", error)
            paths = iter(batch)
    return "python", ((path, python_stamp(path)) for path in paths)
