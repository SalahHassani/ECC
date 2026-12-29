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
