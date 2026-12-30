# ECC

Local code intelligence and task coordination for coding assistants. Python 3.11+, SQLite, optional Git and an optional Rust scanner. The core needs no third-party runtime packages, API key or background service.

**0.3.0 preview** · [Architecture](docs/architecture.md) · [Privacy and removal](SECURITY.md) · [Integrations](docs/integrations.md) · [Benchmarks](benchmarks/README.md) · [Contributing](CONTRIBUTING.md)

ECC traces a change through its consumers, selects tests and assembles cited context. Independent workers can reserve paths, report findings and wait for checks to pass. The local workflow runs offline. External assistant dispatch requires an explicit command.

| Goal | Start here |
|---|---|
| Check privacy and review a patch | [Before sharing or committing](#before-sharing-or-committing) |
| Coordinate independent sessions | [Tasks, claims and handoffs](docs/coordination.md) |
| Connect an assistant | [Local MCP tools](docs/integrations.md#local-mcp-tools) |
| Select affected tests | [Run code analysis locally](#run-code-analysis-locally) |
| Accelerate Git refreshes | [Optional Rust scanner](#optional-rust-scanner) |
| Understand a checkout | [Find code](#find-code) |
| Control prompt size | [Prepare a prompt](#prepare-a-prompt) |
| Recover after a break | [Resume work](#resume-work) |
| Check a change locally | [Route and verify](#route-and-verify) |

This independent implementation was inspired by [Everything Claude Code](https://github.com/affaan-m/ECC). It does not install upstream plugins or reuse their code.

See [offline measurements by version](benchmarks/README.md) and [current limitations](PROJECT_STATE.md).

## Try it without installing packages

With Python 3.11+ and SQLite, build a single portable file from a trusted checkout. Building it requires no network access. The file includes the CLI and the Python scanner. Keep it outside the projects you inspect.

```sh
git clone https://github.com/SalahHassani/ECC.git
cd ECC
python3 -I -S scripts/build_pyz.py
python3 dist/ecc.pyz --version
python3 dist/ecc.pyz -C /path/to/project init
python3 dist/ecc.pyz -C /path/to/project audit
```

Replace the example path. Copy `dist/ecc.pyz` to another machine with a compatible Python installation or keep it here. Run it with `python3 /path/to/ecc.pyz` wherever the guide uses `ecc`. To get a regular `ecc` command, use the installation below.

## Install

```sh
git clone https://github.com/SalahHassani/ECC.git
cd ECC
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
ecc --version
```

For development use `python -m pip install -e '.[dev]'` instead. Keep the environment active when changing directories.

## First five minutes

From the checkout, try ECC on itself.

```sh
ecc                    # show the welcome guide without creating state
ecc start              # initialize and index
ecc search "rank" --limit 2
ecc context "Explain how rank scores matches" --explain --dry-run
ecc status             # last index, local usage and queued tasks
```

For another project use `ecc -C /path/to/project start`. ECC recognizes Git roots from subdirectories and stops at nested checkouts. File arguments are relative to the selected root. In a non-Git directory, run `start` at the intended root. Subsequent queries can find its private settings from a child directory.

**Before indexing sensitive code**, use `ecc init` alone. Run `ecc config`, edit the private TOML exclusions, then run `ecc index`. Initialization is repeatable and leaves source files alone. `ecc doctor` checks Git and SQLite. Status reads the last index without a source scan. Use `ecc start` again to refresh it.

For scripts, use `--json` before or after a command. Success goes to stdout and runtime errors to stderr. Search and board summaries now default to readable terminal output. Use `--quiet` to suppress success output or `--verbose` for diagnostics.

## Run your first team

From this initialized checkout, queue three local checks and a joint review package. The first work command previews the queue.

```sh
ecc team "Review coordination" --file src/ecc/board.py
ecc work
ecc work --jobs 3 --run
ecc task list
```

Open the final ID with `ecc task show ID`. The package combines the requested code with dependency impact, test-link gaps and duplicates. To coordinate separate assistant sessions or require passing checks, follow the [worker guide](docs/coordination.md).

## Find code

```sh
ecc index
ecc map
ecc search "checkLogin" --limit 3
ecc search "checkLogin" --expand
```

Search and map refresh automatically. Run `ecc index --rebuild` to reparse everything. A refresh inventories paths and checks metadata, then reads changed files only. Python uses AST ranges. Other languages use lexical matches. FTS5 searches prefixes, with a substring scan fallback on SQLite builds without FTS5. Results include line ranges, imports and score components. Map reports detected manifests, entry point and framework hints, tests and changed indexed paths.

Git projects must be run at the worktree root. For non-Git directories with a .gitignore, ECC stops to avoid accidentally including ignored content. Edit the TOML shown by `ecc config` to set `exclude = ["internal/*", "*.local.json"]` or change the 512,000 byte file limit. Review your exclusions before indexing. Secret detection is heuristic.

## Prepare a prompt

```sh
ecc context "fix login" --explain --dry-run
ecc context "fix login" --budget 2000 --session login
ecc context "fix login" --expand --budget 6000 --session login
ecc usage --session login
```

Plain output is ready to review and copy. `--explain` includes the text, candidate omissions, score components and estimated input size. ECC looks for matching symbols, paths and terms, boosts working changes and adds likely tests and imports of the top hit. It collapses identical excerpts. Candidates are bounded, so inspect the source before relying on an excerpt.

The economy, balanced and deep profiles allow 1,200, 4,000 and 10,000 estimated tokens. Set `profile` in TOML or override with `--budget`. Required task and root AGENTS.md survive a soft overrun. Use `--hard` to fail instead. A positive `session_limit` caps cumulative estimates per session. A dry run refreshes the index without recording usage.

Estimates use UTF-8 bytes divided by three, rounded up. Usage counts generated packages, even if never sent. Task IDs and package fingerprints are hashes. Actual provider usage and costs remain unknown.

## Resume work

```sh
ecc memory add "Login uses secure cookies" --topic login --file src/auth.py
ecc memory search login
ecc checkpoint "Fix login" --done "Reproduced issue" --next "Check expiry" --tests "One failing test"
ecc handoff --size micro
ecc --json resume
```

Replace the example path with an indexed file. Memory searches skip the source scan when no notes have file references. A changed reference or branch marks a note stale. Different active values with the same category and topic indicate a possible conflict. Context omits both until resolved. Use `memory delete ID` and add a corrected record. Decisions persist, other notes expire after `retention_days`. Review `memory prune` before using `--apply`.

Plain `memory export` writes current nonconflicting note strings to stdout. Import a reviewed JSON array with `memory import PATH`. Imports become observations without file links. Checkpoints remain private and compare the entire indexed snapshot, branch and commit on resume. Handoffs keep the objective and next action even above the target size. Test results are developer-supplied.

## Route and verify

```sh
ecc route "fix a failing test"
ecc skills
ecc agents
ecc context "check login" --skill review
ecc verify
ecc verify --full --run
ecc verify --check lint --run
```

Routing picks the first matching keyword rule, with an exploration fallback. Only one role and one short instruction enter the prompt. Add a table like the following to `skills.toml` beside your private config to extend or override skills.

```toml
[database]
role = "reviewer"
keywords = "schema migration"
instruction = "Check downgrade behavior and migration tests."
```

Verification previews by default. Targeting follows imports and matches changed indexed paths to Python test filenames. No match returns exit 2. Use `--full` for the whole pytest suite. Checks also include Ruff lint and format, mypy types and Python build (requires the optional build package). Install tools in the environment running ECC. Only use `--run` in trusted projects. Tests and build tools execute project code with your permissions. Output includes exit status, parsed counts and a bounded tail. Set `verify_timeout` in seconds and optionally `refresh_after_verify = true` to reindex after verification.

See [assistant handoff and accounting](docs/integrations.md) for Codex, Claude Code and other CLIs.

## Optional Rust scanner

For large Git worktrees on Linux, build a dependency-free helper from this checkout.

```sh
cargo build --manifest-path native/Cargo.toml --release --locked --offline
export ECC_SCANNER="$PWD/native/target/release/ecc-scan"
ecc index
```

Set this variable only to an absolute, trusted executable. The helper batches inode, size and timestamp checks. It receives filtered paths and reads metadata only. Python validates changed paths before reading contents. Missing or incompatible helpers fall back to Python. Unset the variable to disable it. The wheel remains pure Python.

On a Linux fixture of 5,000 unchanged Rust files across 20 Git subdirectories, median refresh time was 414.90 ms in Python and 172.79 ms with the helper across ten alternating pairs. The release executable measured 297,624 bytes. Reproduce from the checkout with `python benchmarks/scanner.py`. This measures warm refreshes only.

## Run code analysis locally

```sh
ecc impact src/ecc/project.py
ecc impact
ecc gaps
ecc duplicates
ecc verify
```

Impact follows imports transitively and explains each hop in `via`. Without paths it starts at changed indexed files. Python test selection uses this graph. Gaps lists source files without a detected path to tests. It cannot measure execution coverage. Matching by module stem and naming conventions can overselect or miss dynamic imports, deleted paths and inline Rust tests. Use full verification for releases. Duplicates groups nonempty identical files by SHA-256 without modifying them.

Rust indexing recognizes common public declarations, modules and use paths lexically. From the Git root, preview `ecc verify --check cargo` or `ecc verify --check clippy`. Add `--run` only for trusted projects. Both use a locked dependency graph and offline Cargo. ECC picks the root Cargo.toml or a single nested manifest. Use `--manifest native/Cargo.toml` to select among crates.

See [coordinating workers](docs/coordination.md) for task dependencies, file reservations, leases and handoffs.

### Private storage

Use `ecc config` to locate your settings. Keep state outside your source tree. ECC rejects unsafe state paths and skips hard-linked files. For upgrade diagnostics and recovery see [security and storage](SECURITY.md#local-storage-checks).

## Before sharing or committing

```sh
ecc init
ecc audit
ecc audit --paths
ecc review
ecc verify
```

`audit` checks supported working files for credential patterns without saving their contents or creating an index. In Git checkouts it also flags tracked sensitive filenames. It reports counts by default. `--paths` shows local locations and `--strict` exits 1 on findings. Patterns can flag test fixtures. See [audit scope](SECURITY.md#audit-scope).

`review` refreshes the index and summarizes staged, unstaged and untracked changes using Git's two-column status codes. It lists potentially affected consumers, test files and missing test links. Deleted, excluded or unindexed changes appear only as an omitted count. The summary contains no patch bodies. Follow up with `ecc impact path/to/file.py` for the dependency chain or `ecc verify` for a test preview.
