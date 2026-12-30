# Changelog

## 0.3.0 preview

- Added a reproducible single-file Python build, a first-run guide, project discovery, `start`, `status`, `review` and `audit`.
- Human-readable search and task summaries replace raw JSON by default. Use `--json` in scripts. File arguments resolve from the project root.
- Hardened file reads, state ownership checks, Git discovery, sensitive pattern detection and assistant environment handling. Review private `workers.toml` settings if a worker relied on inherited credentials.
- Worker previews include the exact prompt. Optional `--expect` enforces its digest. Verification gates now reject stale indexed snapshots. Older gate proofs need fresh checks before dependent claims.

## 0.2.0 preview

- Added optional dependency-free Rust metadata scanning and Rust declaration indexing.
- Added dependency analysis, test-link gaps, duplicate detection and Cargo checks.
- Added a persistent task board, expiring leases, shared reports, bounded local workers and verification gates.
- Added private assistant command configuration and opt-in MCP coordination.
- Removed unnecessary project scans for memory queries with no file references.

## 0.1.0 preview

- Added local indexing, Python symbol lookup, lexical retrieval and task packages.
- Added private notes, stale-state checks, compact handoffs and usage accounting.
- Added single-session task guidance, verification previews, database backups and offline benchmarks.
- Provider handoffs require manual review. Live integrations and comparative AI performance remain unverified.
