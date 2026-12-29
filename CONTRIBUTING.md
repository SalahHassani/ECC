# Contributing

Use Python 3.11 or newer. Follow [installation](README.md#install) with the development extra. From the repository root run the following in the activated environment.

```sh
ruff format --check .
ruff check .
mypy src
pytest -q
python benchmarks/offline.py
```

Add a regression test for behavior changes. For index changes, exercise a second refresh, a deletion and the non-FTS path. Keep optional integrations offline in tests. Use generated fixtures and fake identifiers. Never submit worktree databases, prompts or real credentials.

The CLI dispatches to project settings, privacy filters, indexing, search, context, memory, workflow and adapter modules. See [design](docs/architecture.md) for boundaries. Update examples when options or output change. Describe measured changes and outstanding risks in a focused commit.

## Optional Rust checks

```sh
cd native
cargo fmt --check
cargo test --locked --offline
cargo clippy --locked --offline --all-targets -- -D warnings
cargo build --release --locked --offline
cd ..
pytest -q
python benchmarks/scanner.py
```

Build the release binary before pytest to enable the scanner parity test. Run the Python suite with `ECC_SCANNER` unset to cover the portable default.
