# Design and acceptance criteria

The supplied Everything Claude Code archive (MIT, affaan-m/ECC, b5aa19e) contains 7,171 ZIP entries and 69,063,641 uncompressed bytes including directories, docs, tests and integrations. Its package manifest targets many assistant hosts. Its strongest ideas here are reusable task guidance, verification and session continuity. Replicating provider trees and installing hooks globally would increase maintenance and trust requirements. No upstream code or assets were copied. Archive size is a reference point, not a runtime benchmark.

ECC runs once per command. Python handles syntax and orchestration. SQLite keeps a disposable lexical index alongside separately managed durable records. Git supplies paths and working state. Only the developer decides what leaves the machine. No service, agent swarm, embedding model or managed provider account is required.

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
