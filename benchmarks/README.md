# Offline evaluation

Run from an installed checkout on Linux.

```sh
python benchmarks/offline.py
python benchmarks/offline.py --files 10000
```

The driver creates a private temporary non-Git project with one small Python function per file. It measures startup via a new Python process, builds the index, refreshes it, edits one file, searches for an exact function name and assembles a prompt. Repeated operations use 11 trials. The 95th percentile is the largest sample for this small run. First invocation, initial indexing and one edit each have one observation. The OS page cache is not flushed.

| Operation | [1,000 files](linux.json) | [10,000 files](large.json) |
|---|---:|---:|
| CLI version, median | 100 ms | 110 ms |
| First index | 267 ms | 2,354 ms |
| No changes, median | 36 ms | 314 ms |
| One edit | 39 ms | 381 ms |
| In-process ranked query, median | 7 ms | 11 ms |
| CLI search including refresh, median | 221 ms | 467 ms |
| In-process package with refresh, median | 80 ms | 437 ms |
| Peak driver RSS | 22.3 MiB | 30.9 MiB |
| Expected definition ranked first | 10/10 | 10/10 |

Measured on Linux x86-64, Intel i7-8650U, 15,832 MiB RAM, Python 3.12.3, SQLite 3.45.1 at commit 2c6f98f. Metadata traversal still scales with file count. A first 1,000-file run before filter precompilation measured 61 ms for an unchanged refresh and 221 ms for CLI search. The rerun showed no end-to-end search improvement. Timings vary with machine load.

The 1,000-file package was estimated at 96 tokens versus 19,300 for all synthetic source. Dumping every file is an intentionally naive reference, not a measured assistant baseline. This fixture does not establish task success, real-world relevance or provider savings.

## Fair provider comparisons

No external agents ran. For a future opt-in experiment, freeze the repository revision, model, tools, permissions and acceptance tests. Run each task on clean copies with the native assistant, upstream ECC and this CLI separately. Include simple edits, cross-file fixes, new tests, documentation, review and resuming a checkpoint. Preserve unsuccessful trials. Record uncached and cached input, output, tool usage, retries, elapsed time, cost and test outcomes. Divide total measured input plus output across all trials by successful tasks, avoiding double counting. Report zero successes as undefined.

See the [comparison with Everything Claude Code](comparison.md) for distribution size, memory use and shared note lookup timings.

## 0.2 scanner experiment

Run [the optional scanner benchmark](scanner.py) after building the release executable. See [setup and measurements](../README.md#optional-rust-scanner). The earlier package comparison and source retrieval runs above refer to the 0.1.0 preview. Rebuild packages before comparing a later checkout.
