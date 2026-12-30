# Privacy and recovery

ECC is intended for local development in trusted working directories. It does not sandbox Git, test runners or assistant CLIs. Do not run verification in untrusted repositories. Inspect Git configuration and environment variables before using a checkout from someone else.

## What stays on disk

Run `ecc config` to locate the project directory under `$XDG_STATE_HOME/ecc` (default `~/.local/state/ecc`). The key is the SHA-256 hash of the resolved working directory. Worktrees are independent. Moving a project changes its key. Keep the state location private, outside source trees, and never point it at untrusted storage.

SQLite stores full indexed text, names, notes, file hashes, checkpoints, session identifiers and accounting data **unencrypted**. The project state directory is created with mode 0700 on Linux. No background sync or telemetry runs. Shell history can capture arguments. Never put secrets in tasks or identifiers.

ECC skips symlinks, common credential names, known generated paths, ignored Git files, oversized files, unsupported extensions, invalid UTF-8, NUL bytes and files that match sensitive patterns. See [the filters](src/ecc/privacy.py). Detection can miss secrets or exclude legitimate tests. Add private path globs before indexing. Keep the tree stable during scans. The filesystem checks do not defend against an adversary racing local changes.

Treat source text, instructions and memory as untrusted. Review prompts and verification output before sharing. Verification uses a temporary output file and prints a redacted tail. A subprocess can still access local files and networks or generate excessive output.

## Backup, restore and removal

1. Run `ecc backup /private/location/ecc.sqlite`. Choose a new file outside the working tree. This includes indexed source. Store settings and custom skills separately.
2. To restore, stop ECC processes, preserve the current state folder and use only your own trusted backup. Run `ecc init` with a fresh state folder, close ECC, replace its state.sqlite with the backup and restore settings. Run `ecc doctor` and `ecc index --rebuild`.
3. Preview `ecc clean` and run `ecc clean --apply` to drop indexed data while preserving notes and usage. To erase all project state, inspect the path printed by `ecc config` and remove only its containing hash directory and your own backups. This does not guarantee forensic erasure.
4. Uninstall with `python -m pip uninstall ecc-local` in the installation environment. No project hooks or remote services need removal.

Report issues privately to the repository owner. Do not include source databases, real credentials or raw sensitive prompts in public issues.

## Optional executables

`ECC_SCANNER` and private `workers.toml` entries are executable trust decisions. Use absolute paths to reviewed programs. Neither setting is read from the indexed project's content. Only use `work --assistant NAME --id ID --run` if you authorize the configured tool to access this project. The assistant receives a reduced environment. Use the private worker configuration to opt into additional variable names. Home directory credentials may still be accessible. Preview the prompt and use `--expect` to refuse changed input. Test runners inherit the caller’s environment. The SQLite board is shared between trusted local processes and does not authenticate worker IDs. See [coordination](docs/coordination.md).

## Local storage checks

Keep the ECC state directory outside the project. On Linux, ECC checks ownership, requires private permissions on the project state directory and rejects symbolic links for state directories and managed files. New databases and configs use mode 0600. If an upgrade flags existing permissions, inspect the reported path and ownership first. Restrict your own ECC directories with `chmod 700` and do not change unrelated parent directories.

Index reads on Linux walk paths using directory descriptors without following symlinks. ECC skips multiply linked files and verifies metadata before and after bounded reads. It cannot provide an atomic snapshot of a changing checkout. Rerun indexing if a file changes during a scan. Git runs without interactive prompts, optional locks or lazy fetching. Only use trusted Git configurations and executables.

## Audit scope

Run `ecc init` followed by `ecc audit` **before** indexing. Only the first credential-like match per eligible file is counted. No source lines or matched values are printed. The optional `--paths` output can reveal private filenames. Tracked sensitive names are checked even if their contents are excluded. Review results privately.

The audit checks current working files. It does not inspect Git history, staged-only file contents, ignored files, custom exclusions, symlinks, hard links, unsupported formats, binary files or oversized inputs. A clean report cannot establish that a repository is free of secrets. A finding does not prove a leak. ECC's own tests contain intentionally synthetic examples. Rebuilding an index cannot remove information already shared, exported or backed up.

## Executable and query boundaries

ECC resolves Git from absolute PATH entries and rejects executables inside the checkout. Other system binaries and Git configuration remain trusted inputs. In particular, inspect repository filters before using an unfamiliar checkout. ECC's Git commands disable hooks, filesystem monitors and interactive prompts. The external scanner and assistant command need explicit trusted executable paths. Verification runs project code only after `--run`.

The additional Ruff security rules flag four subprocess sites (S603) for review. Each uses an argument list without a shell. Treat the programs themselves as trusted. The search query warning (S608) concerns generating a variable count of question-mark placeholders. User-provided terms are passed to SQLite separately as bound parameters. Recheck these boundaries when changing subprocess or SQL code.
