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

## Release checks

Build the portable CLI with `python3 -I -S scripts/build_pyz.py`. This replaces `dist/ecc.pyz` atomically and prints its SHA-256 digest. The portable test checks byte-for-byte reproducibility within the same environment and runs the CLI with site packages disabled. Build a wheel separately with `python -m pip wheel --no-deps . -w dist`. Install into a clean environment and exercise `start`, `audit`, `review` and a small team workflow. Review additional warnings with `ruff check --select S src scripts` against the [documented trust boundaries](SECURITY.md#executable-and-query-boundaries).
