# Assistant handoff

ECC produces plain text. Review it locally, then choose whether to send it. External assistants may use their own tools, read other files, retain data or bill your account. ECC does not enforce provider permissions or context limits.

| Host | Transfer | Availability | Usage |
|---|---|---|---|
| Generic CLI or chat | Copy plain output or pass it over stdin | Local generation tested | Manual import |
| [Codex](https://developers.openai.com/codex/noninteractive/) | stdin plus an explicit task | Documented, live run untested | Manual import |
| [Claude Code](https://code.claude.com/docs/en/cli-reference) | stdin with print mode | Documented, live run untested | Manual import |
| OpenCode | Manual copy | Untested | Manual import |

`ecc providers` checks PATH only. It cannot verify authentication, model access or CLI versions.

## Review locally

In a trusted shell, keep the package outside the project. This example uses a temporary private file.

```sh
prompt=$(mktemp) || exit 1
ecc context "Review login validation" --hard > "$prompt" && cat "$prompt"
```

Only after reviewing a successful export, choose one of the following commands. Either can send data externally and incur costs.

```sh
codex exec "Review the supplied context for validation bugs." < "$prompt"
claude -p "Review the supplied context for validation bugs." < "$prompt"
```

Delete the temporary file afterward with `rm -- "$prompt"`. Copy and paste works without these CLIs.

## Import reported usage

Use `ecc record /path/to/event.json` once per real measurement. The schema below uses illustrative counts. Supply your own event ID and match the task ID from `ecc context --explain` for easier comparison.

```json
{"event":"run-1","provider":"generic","session":"dev","task":"login","input":800,"output":130,"cached":400}
```

Input includes cached tokens. Optional cached, tool and agent counts remain unknown if missing. Never add tool or agent counts to totals without checking whether the provider already included them. The reported section of `ecc usage` aggregates manual entries separately from estimated packages. It cannot independently verify them. Use opaque IDs without private data.

## Local MCP tools

Use `ecc mcp` to let a compatible assistant query an initialized project directly. The process handles one request at a time, opens no port and exits when stdin closes. Configure your client with the absolute path to the installed ECC executable and set its working directory to the project root. For a client accepting a server entry with command, args and cwd, the entry looks like this.

```json
{
  "command": "/absolute/path/to/venv/bin/ecc",
  "args": ["mcp"],
  "cwd": "/absolute/path/to/project"
}
```

Client configuration formats vary. Use a separate process per agent. This implementation targets the [2025-11-25 MCP lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and [tool calls](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). Request frames are limited to 64 KiB. Local protocol tests cover initialization, discovery and calls. Live host compatibility remains unverified.

| Tool | Purpose |
|---|---|
| ecc_search | Return up to three ranked excerpts for a query |
| ecc_impact | Trace consumers and tests for an indexed project file |
| ecc_context | Assemble a dry-run package under a hard 1,200 estimated token budget |
| ecc_tasks | List up to 50 queued or running tasks |
| ecc_claim | Claim a manual task by ID, including any prerequisite reports |
| ecc_renew | Extend a current lease by ten minutes |
| ecc_update | Submit a note, finish or fail a claim using its ID and attempt |

The last three tools require `ecc mcp --worker alice`. Each connection can update only its own active claims. Worker names are labels, not authentication. Closing the connection leaves the lease to expire. This interface cannot start subprocess workers, run project tests, modify source files or create tasks. Read tools may refresh private SQLite caches. Responses can contain source code, task titles and notes. Connect only to clients you trust with this data.
