"""Build the portable ECC CLI using Python's standard library only."""

import argparse
import hashlib
import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOT = b"""import sys
if sys.version_info < (3, 11):
    sys.exit("ECC requires Python 3.11 or newer")
from ecc.cli import main
raise SystemExit(main())
"""


def build(dest: Path) -> str:
    source = ROOT / "src" / "ecc"
    if dest.suffix != ".pyz" or dest.is_symlink():
        raise ValueError("Choose a regular .pyz output path")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        target = Path(tmp) / "ecc.pyz"
        target.write_bytes(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(target, "a") as archive:

            def add(name: str, data: bytes) -> None:
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(
                    info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
                )

            add("__main__.py", BOOT)
            for path in sorted(source.glob("*.py")):
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Only regular Python source files can be packaged")
                add("ecc/" + path.name, path.read_bytes())
        target.chmod(0o755)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        os.replace(target, dest)
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "ecc.pyz")
    output = parser.parse_args().output
    print(build(output), output)
