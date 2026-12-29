# Project state

Version 0.2.0 preview. Python and SQLite provide retrieval, context budgets, memory, transactional work claims and verification records. Rust is optional. [Architecture](docs/architecture.md) · [Worker guide](docs/coordination.md) · [Privacy](SECURITY.md)

- The local team workflow runs deterministic code analysis in a bounded thread pool and prepares a combined handoff. No model is needed.
- Independent assistant sessions can claim manual tasks through the CLI or stdio MCP. External program dispatch is explicit per task. Providers were not called during testing.
- Linux checks cover 44 Python tests, two Rust tests, Ruff, mypy and Clippy. The Rust benchmark measures unchanged metadata refreshes. The [upstream comparison](benchmarks/comparison.md) applies to 0.1.0 only.
- Remaining work includes richer import resolution, verification invalidation after edits, automatic worktree isolation, host interoperability tests and model-based cost and quality evaluation. File reservations are cooperative. Linux is the only tested platform.
