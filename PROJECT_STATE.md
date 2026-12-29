# Project state

Phase 7, local preview. The CLI covers a first pass through phases 1–6. See [architecture](docs/architecture.md), [measurements](benchmarks/README.md) and [privacy](SECURITY.md).

Python and SQLite handle incremental file contents, a symbol table, optional FTS5, package accounting and branch-aware memory. Git is optional outside repositories. Tests cover corruption, process interruption, concurrent writers, working tree changes, handoffs, exclusions, limits and verification failures.

Linux verification on Python 3.12.3 passed 22 tests, Ruff and mypy. Windows, macOS, Python 3.11 and paid assistant runs are untested.

Next priorities are reducing metadata traversal, richer import resolution, diff-aware context, scoped instruction discovery, persistent verification history and measured end-to-end task comparisons. Current ranking is lexical. Topic conflicts are heuristic. Provider accounting requires manual entry. Cost limits, automatic agent delegation, semantic retrieval and external Memory Engine integration are absent.

A clean wheel install also passed a local smoke test covering initialization, indexing this checkout, exact symbol search, prompt generation and checkpoint handoff.
