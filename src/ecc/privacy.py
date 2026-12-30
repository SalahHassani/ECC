import os
import re
from fnmatch import fnmatch, translate
from pathlib import Path

from .project import Project, git

SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "__pycache__",
    "target",
    "build",
    "dist",
    "coverage",
    ".next",
    ".cache",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".tox",
    ".nox",
    ".ecc",
    ".ssh",
    ".aws",
    ".azure",
    ".gnupg",
    ".kube",
    ".config",
    ".codex",
    ".npm",
    ".terraform",
    "site-packages",
}
PRIVATE = (
    ".env*",
    "*.env*",
    "*credential*",
    "*secret*",
    "*password*",
    "*passwd*",
    "*.pem",
    "*.p8",
    "*.pfx",
    "*service-account*",
    ".pypirc",
    ".dockerconfigjson",
    "kubeconfig*",
    "*id_ecdsa*",
    "*.tfstate*",
    "application_default_credentials.json",
    "*.key",
    "*.p12",
    "*.jks",
    "*.kdbx",
    "id_rsa*",
    "id_ed25519*",
    "*token.json",
    "*passport*",
    "*identity*",
    "*service_account*",
    "auth.json",
    ".netrc",
    ".npmrc",
)
GENERATED = re.compile(
    "|".join(
        map(translate, ("*.min.*", "*.generated.*", "*-lock.json", "*.map", "*.lock"))
    ),
    re.I,
)
PRIVATE_NAME = re.compile("|".join(map(translate, PRIVATE)), re.I)
SENSITIVE = re.compile(r"""(?ix)
    -----BEGIN\s+(?:[A-Z0-9 ]+\s+)?PRIVATE\s+KEY-----
    |(?:sk-|github_pat_|gh[pousr]_|AKIA|xox[baprs]-)[\w-]{12,}
    |(?:password|passwd|secret|api[_-]?key|token|authorization|access[_-]?key)[\x22']?\s*[:=]\s*\S+
    |eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}
    |(?:client[_-]?secret|private[_-]?key|refresh[_-]?token|connection[_-]?string)[\x22']?\s*[:=]\s*\S+
    |bearer\s+\S+|://[^/\s:]+:[^/\s@]+@
""")


def clean(text: str) -> str:
    if "PRIVATE KEY-----" in text.upper():
        return "[redacted key material]"
    return "".join(
        "[redacted]\n" if SENSITIVE.search(line) else line
        for line in text.splitlines(True)
    )


def excluded(path: Path, p: Project) -> bool:
    name = path.as_posix()
    return (
        any(
            part.lower() in SKIP or GENERATED.match(part) or PRIVATE_NAME.match(part)
            for part in path.parts
        )
        or any(fnmatch(name, pat) for pat in p.config["exclude"])
        or not name.isprintable()
        or bool(SENSITIVE.search(name))
    )


def candidates(p: Project):
    """Return prefiltered names. The scanner must check file type before reading."""
    top = git("rev-parse", "--show-toplevel")
    if top:
        if Path(top) != p.root:
            raise ValueError("Run from the Git worktree root")
        names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        ignored = git("ls-files", "-z", "--cached", "--ignored", "--exclude-standard")
        if names is None or ignored is None:
            raise ValueError("Cannot determine Git exclusions")
        for name in sorted(set(names.split("\0")) - set(ignored.split("\0"))):
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or excluded(path, p):
                continue
            yield path
        return
    if Path(".git").exists():
        raise ValueError("Git unavailable or repository inaccessible")
    for folder, dirs, files in os.walk("."):
        base = Path(folder)
        if (base / ".gitignore").exists():
            raise ValueError("Initialize Git to apply .gitignore safely")
        dirs[:] = [
            d
            for d in dirs
            if not excluded(base / d, p)
            and not (base / d / ".git").exists()
            and not (base / d).is_symlink()
            and (base / d).absolute() != p.home
        ]
        for name in files:
            path = base / name
            if not excluded(path, p):
                yield path
