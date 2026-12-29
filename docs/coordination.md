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
