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
