"""Private state validation and bounded reads from the working tree."""

import os
import stat
from contextlib import ExitStack
from pathlib import Path


def validate_state(root: Path, home: Path) -> None:
    if home.resolve().is_relative_to(root):
        raise ValueError("Move XDG_STATE_HOME outside the project before using ECC")
    for folder in (home.parent, home):
        if folder.is_symlink():
            raise ValueError("ECC state directories cannot be symbolic links")
        if folder.exists() and os.name == "posix":
            info = folder.stat()
            mask = 0o077 if folder == home else 0o022
            if info.st_uid != os.geteuid() or info.st_mode & mask:
                raise ValueError(
                    f"Check ownership of {folder} and restrict it to mode 0700"
                )
    for name in (
        "config.toml",
        "workers.toml",
        "skills.toml",
        "state.sqlite",
        "state.sqlite-wal",
        "state.sqlite-shm",
        "state.sqlite-journal",
    ):
        path = home / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (
                os.name == "posix"
                and (info.st_uid != os.geteuid() or info.st_mode & 0o002)
            )
        ):
            raise ValueError(f"Unsafe private state file: {name}")


def stamp(info: os.stat_result) -> str:
    return f"{info.st_ino}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}"


def read_source(path: Path, expected: str, limit: int) -> bytes | None:
    """Bind the metadata check and read to the same descriptor."""
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Invalid source path")
    with ExitStack() as stack:
        if os.name == "posix" and os.open in os.supports_dir_fd:
            parent = None
            for part in path.parts[:-1]:
                parent = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
                )
                stack.callback(os.close, parent)
            fd = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
            stream = stack.enter_context(os.fdopen(fd, "rb"))
        else:
            if path.resolve() != path.absolute():
                raise ValueError("Unsafe source path")
            stream = stack.enter_context(path.open("rb"))
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            return None
        if stamp(info) != expected:
            raise ValueError("File changed before reading. Run ecc index again.")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size or stamp(os.fstat(stream.fileno())) != expected:
            raise ValueError("File changed during reading. Run ecc index again.")
        return data


def tool_environment(extra: tuple[str, ...] = ()) -> dict[str, str]:
    # The caller may explicitly grant additional named variables to an assistant.
    names = (
        "PATH",
        "HOME",
        "LC_ALL",
        "LANG",
        "TMPDIR",
        "SYSTEMROOT",
        "WINDIR",
        "USERPROFILE",
        "TEMP",
        "TMP",
        *extra,
    )
    return {name: os.environ[name] for name in names if name in os.environ}
