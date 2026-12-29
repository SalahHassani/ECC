# ECC 0.1.0 versus Everything Claude Code 2.2.3

Compared [our checkout at 5443c28](https://github.com/SalahHassani/ECC/tree/5443c28) with the supplied [upstream source at b5aa19e](https://github.com/affaan-m/ECC/tree/b5aa19e15c8fd370319ea22f8d1104d42aa0af34). [Raw results](comparison.json) and [benchmark driver](comparison.py) are included.

**The clearest advantage is distribution size.** The wheel is about 1/352 the size of the npm tarball. The smaller catalog explains part of the difference. Peak memory fell on both measured operations. Search latency went up on the shared note lookup.

| Measurement | Original | Ours | Change relative to original |
|---|---:|---:|---:|
| Compressed distribution | 8,221,753 B | 23,353 B | −99.72% |
| Files in distribution | 3,060 | 17 | −99.44% |
| Unpacked payload | 22,852,884 B | 55,100 B | −99.76% |
| Direct runtime packages | 5 | 0 | 5 fewer |
| Root AGENTS.md | 13,278 B | 240 B | −98.19% |
| Help, median elapsed | 98.61 ms | 87.49 ms | −11.28% |
| Help, p95 elapsed | 108.67 ms | 110.10 ms | +1.32% |
| Help, median peak RSS | 55,304 KiB | 14,968 KiB | −72.94% |
| Memory search, median elapsed | 110.32 ms | 146.08 ms | +32.41% |
| Memory search, p95 elapsed | 131.44 ms | 183.50 ms | +39.61% |
| Memory search, median peak RSS | 64,576 KiB | 20,864 KiB | −67.69% |

## What the measurements mean

- The npm archive and wheel use different compression formats. Unpacked payload sums file bytes before installation. Both omit the runtime, downloaded dependencies, compiled caches, generated indexes and user data. These figures do not represent total disk use or a minimum installation. The original supports selective installs, including a minimal Claude plan.
- Both tools were run on the same Linux machine (Intel i7-8650U, Python 3.12.3, Node 26.15.0, npm 11.21.3). Each operation had one warm-up, then 21 alternating-order pairs. Elapsed time includes process startup and GNU time. Peak resident memory is the median of the individual peak readings. These are small local trials, not universal speed guarantees.
- Help used the main CLI for each. The original top-level memory wrapper returned no output in a preliminary check. The timed note test therefore invoked upstream scripts/memory.js directly and our installed ecc memory search. The difference in dispatch matters. Both searched the same 20 synthetic note bodies for marker017 in a new Git repository. The driver verified one matching result on every invocation. Our command also refreshes project state and checks note freshness. This test does not measure source-code search or complex relevance.
- Root instruction file length measures only that file. Upstream's Lean Codex preview selected three discovery entries and routed 326 others. It projected 1,219 bytes of skill metadata. A full catalog is not automatically sent to the model. Neither archive bytes nor instruction bytes measure billable tokens.

## Capability trade-offs

| Area | Original | Ours |
|---|---|---|
| Guidance | 329 top-level skill definitions and 72 agent Markdown files | 13 short routing rules and five roles in one session |
| Memory | Project, team and user scopes, cross-host handoff, optional MCP | Project SQLite notes with file fingerprints, conflict flags and checkpoint drift checks |
| Assistant support | Host installers, plugins, hooks, managed profiles and orchestration | Reviewable text output, CLI detection and manual usage import |
| Source context | Skill selection and host tools, with no equivalent source benchmark run here | Python AST, lexical search, change boosts, excerpt budgets and explanations |
| Portability | Multiple host targets | Tested on Linux only |

The original has broader integrations. Our strongest measured fit is a small local utility. Our own [source retrieval benchmarks](README.md) are separate. No head-to-head evidence establishes better coding quality, lower API costs or fewer retries.

## Repeat the comparison

Only run trusted checkouts. The driver executes both CLIs locally. Use an isolated environment with Git and GNU time. Build upstream with `npm ci --omit=dev --ignore-scripts` followed by `npm pack --ignore-scripts` in the upstream root. Build our wheel with `python -m pip wheel . --no-deps` at the pinned revision and install it into a fresh virtual environment. Pass the four paths in this order.

```sh
python benchmarks/comparison.py /path/to/upstream /path/to/ecc-universal.tgz /path/to/ecc_local.whl /path/to/venv/bin/ecc
```

For the upstream profile inspection use `node scripts/profile.js preview lean@1 --target codex --selection auto --json`. Count skills with the skills/*/SKILL.md glob and agent documents with agents/*.md. Compare direct dependencies in package.json and pyproject.toml.

## Next comparisons

1. Measure note lookup and stale-reference detection at 20, 1,000 and 10,000 notes across different project sizes. Separate startup, refresh and query time.
2. Build a labeled set of cross-file bugs, test failures and documentation questions. Measure required-file recall, irrelevant excerpts and omitted critical lines under identical prompt budgets.
3. Compare a native assistant, upstream Lean and this CLI with the same model, clean revisions and hidden tests. Count retries and input plus output from failed attempts in total tokens per successful task. Track latency, cached usage, cost and test success separately. This requires authorized provider runs.
