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

## Find code

```sh
ecc index
ecc map
ecc search "checkLogin" --limit 3
ecc search "checkLogin" --expand
```

Search and map refresh automatically. Run `ecc index --rebuild` to reparse everything. A refresh inventories paths and checks metadata, then reads changed files only. Python uses AST ranges. Other languages use lexical matches. FTS5 searches prefixes, with a substring scan fallback on SQLite builds without FTS5. Results include line ranges, imports and score components. Map reports detected manifests, entry point and framework hints, tests and changed indexed paths.

Git projects must be run at the worktree root. For non-Git directories with a .gitignore, ECC stops to avoid accidentally including ignored content. Edit the TOML shown by `ecc config` to set `exclude = ["internal/*", "*.local.json"]` or change the 512,000 byte file limit. Review your exclusions before indexing. Secret detection is heuristic.
