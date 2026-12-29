# Design and acceptance criteria

The supplied Everything Claude Code archive (MIT, affaan-m/ECC, b5aa19e) contains 7,171 ZIP entries and 69,063,641 uncompressed bytes including directories, docs, tests and integrations. Its package manifest targets many assistant hosts. Its strongest ideas here are reusable task guidance, verification and session continuity. Replicating provider trees and installing hooks globally would increase maintenance and trust requirements. No upstream code or assets were copied. Archive size is a reference point, not a runtime benchmark.

Most commands run once. The optional stdio MCP server runs until its client disconnects. Python handles syntax and orchestration. SQLite keeps a disposable lexical index alongside separately managed durable records. Git supplies paths and working state. Only the developer decides what leaves the machine. No service, agent swarm, embedding model or managed provider account is required.

| Stage | Acceptance check |
|---|---|
| Foundation | Install in isolation, initialize twice without data loss, reject bad configuration |
| Retrieval | Skip unchanged documents, remove stale paths, retrieve exact symbols with and without FTS5 |
| Context | Keep requirements, cite sources, disclose omissions and budget pressure |
| Memory | Detect drift after edits and retain useful handoffs across processes |
| Workflow | Select one role and run only explicitly authorized verification |
| Interchange | Produce reviewable input without invoking an assistant |
| Evaluation | Publish reproducible local measurements and separate estimates from usage |

Targets are under 5 MB of core source, 150 ms CLI startup and 100 ms warm retrieval. Provider comparisons require controlled successful tasks. Offline timings alone cannot establish savings.

## Data flow

```mermaid
flowchart LR
    A[Working tree] --> B[Exclusions and fingerprints]
    B --> C[SQLite files and definitions]
    C --> D[Ranked excerpts]
    E[Task and role] --> F[Context budget]
    D --> F
    G[Validated notes] --> F
    F --> H[Reviewable prompt]
    F --> I[Local estimate ledger]
```

The optional Rust helper batches metadata checks and leaves content reads to Python. A refresh holds a SQLite write transaction while reconciling paths. Fingerprints use inode, size, modification time and change time. Content hashes validate notes. Deleted and newly excluded entries leave the index on refresh. The scanner still inventories all candidate paths. An interrupted write rolls back. The disposable index and durable records share a database, so use the backup command before recovery work.

Search considers up to 250 FTS matches plus exact definitions. It adds four points per matched term, 30 for a symbol, 12 for a path and two for a working change. Ties use lexical path order. Context examines up to ten ranked results by default or 24 with expansion. It appends likely related files from the leading match, then checks up to five relevant notes. It skips duplicate excerpts and optional blocks that exceed the remaining budget. The explanation covers considered blocks, not every file in the repository.

## Extension boundaries

- Add a suffix to `LANG` in `src/ecc/index.py`. Extend `analyze` if reliable syntax information is available. Preserve the lexical fallback and bump the fingerprint version when cached analysis changes.
- Provider adapters describe transfer formats. No remote SDK is imported. Reported counts go in a separate table from locally generated estimates.
- A future Memory Engine adapter can consume the reviewed string array produced by `memory export`. Return only approved strings to `memory import`. This interchange is lossy and does not synchronize history, trust or deletions.
