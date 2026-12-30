# Coordinate work across sessions

Run commands in the same initialized project root. ECC stores tasks and event history in the project's private SQLite database. No server is required. Each worker can be a person, a separate assistant session with shell access or a local process.

## Two-session handoff

The example assumes an empty board. Use the actual IDs and attempt numbers returned on your machine.

```sh
ecc task add "Fix parser" --assign alice --file src/parser.py --priority 5
ecc task add "Review parser" --skill review --after 1 --assign bob
ecc task claim alice --id 1
ecc task note 1 alice 1 "Reproduced empty input failure"
ecc task renew 1 alice 1 --lease 900
```

Alice makes the change in her editor, runs checks, then records the actual result. Bob gets the completed dependency result under `inputs`.

```sh
ecc task finish 1 alice 1 "Parser now rejects empty input. Review the error case."
ecc task claim bob
ecc task show 1
ecc task list
```

Use `ecc task fail ID WORKER ATTEMPT "reason"` on failure. After resolving the blocker use `ecc task retry ID`. A cancelled task is terminal and blocks its dependents. Replace those tasks if needed.

## Coordination rules

- Every dependency must already exist. Repeat `--after` for fan-in. Ready tasks are ordered by descending priority then creation ID. Filter claims by `--role`. An explicit `--assign` takes precedence over unassigned workers.
- Repeat `--file` for relative files or directories. A running task excludes overlapping paths including descendants. The board coordinates cooperative claims. It cannot stop direct writes by editors, enforce permissions or protect omitted paths.
- Claims expire after 600 seconds unless renewed. The next board operation reclaims expired work. Each claim increments the attempt number. A late result from an earlier attempt is rejected even if the same worker reclaimed the task. Reconcile any partial changes before retrying.
- Task IDs and worker names are coordination labels without authentication. Use a trusted local environment. A project board follows the checkout directory across branches. Finish or cancel outstanding work before switching branches. Different worktrees have separate boards.
- Keep results short and omit secrets. Tasks and notes persist in local backups. A human marking a task finished supplies a claim, not proof that tests passed.

## Run a team locally

```sh
ecc team "Review task coordination" --file src/ecc/board.py
ecc work
ecc work --jobs 3 --run
ecc task list
ecc task show 4
```

Replace the path with an indexed file and use the final ID printed by `team`. The command atomically queues impact analysis, duplicate detection and test-link analysis, then queues one context package depending on all three. No model is called. The package includes compact reports, file excerpts, task guidance and matching memory. For a single package, use `ecc context "Review behavior" --file path/to/source.py`. Requested excerpts take priority and fail explicitly if they cannot fit.

`work` previews queued local actions including blocked ones. With `--run` it refreshes the index once and processes eligible work until the queue stops making progress or reaches `--limit` (default 20, maximum 100). Keep source files stable during the batch. One worker runs by default. Up to eight threads can work on disjoint reservations. SQLite serializes writes. Use `--id` to run a single ready task or `--worker` and `--role` to filter assignments. Exit 2 means no eligible work, exit 1 indicates a failure. Inspect failed tasks before retrying.

Available local actions are `impact`, `duplicates`, `gaps`, `map` and `context`. Create custom graphs with `ecc task add "title" --action ACTION --after ID`. Use existing indexed files for impact and context tasks. Local reports include counts and up to eight samples per list. Rerun the standalone command for full results. Context generation uses the task's hard estimated budget and the shared workers session. All worker results are limited to 16,000 characters.

## Dispatch one assistant task

Only configure **trusted** programs. Create `workers.toml` beside the private config shown by `ecc config`. Each entry names a program accepting a UTF-8 prompt on stdin and returning a concise answer on stdout. Replace this illustrative path with your installed executable.

```toml
[reviewer]
argv = ["/absolute/path/to/assistant", "review"]
```

```sh
ecc task add "Review the parser" --action assistant --skill review --budget 2400
ecc work --assistant reviewer --id 5
ecc work --assistant reviewer --id 5 --run
ecc task show 5
```

Substitute the new ID. For an eligible task, the preview shows the exact prompt, executable path, requested environment variable names and a prompt_sha256 digest. The preview does not charge the usage ledger. Review the prompt and the private configuration first. To reject input changes, append `--expect DIGEST` to the run command using the preview digest. A mismatch fails the claim without starting the program or recording usage. Retry the task and review again. This check covers the UTF-8 prompt only. It does not pin the executable, its arguments, environment or repository state. External dispatch is never part of a default batch. Each invocation requires one explicit task ID and a named program. No shell is added. A successful exit and nonempty output record a completed response. Verify any claims separately. A failure, timeout or sensitive-looking output marks the task failed. The worker checks cancellation while waiting and rejects stale results. A timeout uses the private `verify_timeout` setting.

These processes inherit the current directory, filesystem access and network privileges. ECC passes only basic path, home, locale and temporary-directory variables by default. To grant extra variables, add a list of names such as `pass_env = ["MY_MODEL_KEY"]` under the worker's private TOML section. Never put the value there. Programs can still read files under your account, including saved credentials. They can transmit source code, consume credits and change files. The recursion guard prevents accidental nesting through `ecc work`. It is not a security sandbox. Never place secrets in argv. Local task history can contain source excerpts and responses.

## Gate a handoff on a real check

Give a dependent task a prerequisite with action `pytest`, `cargo-test` or `lint`. The usual `finish` command cannot complete a verification task. A passing run records exit status and parsed counts. A failing run leaves downstream work blocked.

```sh
ecc task add "Verify parser" --action pytest
ecc task add "Review results" --after 1 --skill review
ecc task claim ci --id 1
ecc task verify 1 ci 1
ecc task verify 1 ci 1 --run
```

Use the returned IDs and attempt number. The preview does not execute tests. Only pass `--run` in a trusted checkout. The command runs the full configured check. ECC fingerprints the Git branch, commit and indexed file contents before and after the check. A change during a successful check fails the gate. Inspecting or claiming a directly dependent queued task rechecks this fingerprint. A mismatch or legacy proof without a fingerprint marks the prerequisite failed and records a stale event. This can refresh the index. Retry the verification task to unblock the queue. Changes to ignored files, external dependencies or environment variables are outside the fingerprint. Running or completed downstream tasks are not rolled back. After failure, fix the problem, retry the task and claim a new attempt. The automatic worker pool never runs project checks.
