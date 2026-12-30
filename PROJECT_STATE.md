# Project state

Version 0.3.0 preview. Python and SQLite provide retrieval, context budgets, memory, transactional work claims and verification records. Rust is optional. [Architecture](docs/architecture.md) · [Worker guide](docs/coordination.md) · [Privacy](SECURITY.md)

- The local team workflow runs deterministic code analysis in a bounded thread pool and prepares a combined handoff. No model is needed.
- Independent assistant sessions can claim manual tasks through the CLI or stdio MCP. External program dispatch is explicit per task. Providers were not called during testing.
- Linux checks cover 71 Python tests, two Rust tests, Ruff, mypy and Clippy. The Rust benchmark measures unchanged metadata refreshes. The [upstream comparison](benchmarks/comparison.md) applies to 0.1.0 only.
- Remaining work includes richer import resolution, automatic worktree isolation, host interoperability tests and model-based cost and quality evaluation. File reservations are cooperative. Linux is the only tested platform.

- Portable builds use `python3 -I -S scripts/build_pyz.py`. See [audit scope](SECURITY.md#audit-scope) and [verification gates](docs/coordination.md#gate-a-handoff-on-a-real-check). The prompt digest checks reviewed bytes only. No independent security audit or live provider comparison has been performed.
