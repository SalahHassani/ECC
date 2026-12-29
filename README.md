# ECC

A local context builder for coding assistants. Python 3.11+, SQLite and optional Git. No runtime packages, daemon, telemetry or API key.

[Design and roadmap](docs/architecture.md)

## Install

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ecc --version
```

From the root of the project you want to explore, run `ecc init`, then `ecc doctor`. Repeat commands from that same directory. `ecc config` prints the location of your private TOML settings. Add `--json`, `--quiet` or `--verbose` before a command. Initialization is idempotent and leaves source files alone.
