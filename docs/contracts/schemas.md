# Schemas — IF-0009

Two JSON formats of the agent-events feature. Design:
`requirements/features/agent-events.md`; CLI: IF-0007, IF-0008 in `cli.md`.
The composed tool configs (JSONC, JSON, TOML) remain owned by
`scripts/render-configs.py` and IF-0002 / IF-0002b.

## Event record (one JSON object per line)

```json
{"v":1,"ts":1767225600,"tool":"claude","event":"agent.ask","session_id":"abc123","parent_id":null,"cwd":"/mnt/projects/tools/agent-team","title":null,"data":{"questions":[{"header":"Scope","question":"Which tools?","options":["opencode","claude","codex"]}]}}
```

| Field | Type | Rule |
| --- | --- | --- |
| `v` | integer | schema version, `1` |
| `ts` | integer | epoch seconds, UTC, from the tool host clock at emit |
| `tool` | string | `opencode` \| `claude` \| `codex` |
| `event` | string | `session.start` \| `turn.start` \| `turn.resume` \| `agent.stop` \| `agent.ask` \| `permission.ask` \| `session.end` |
| `session_id` | string | tool-native session id, non-empty (else `unknown`); stored raw, not sanitised (the filename keeps 100 chars) |
| `parent_id` | string \| null | always present; parent session for a subagent, else `null` |
| `cwd` | string \| null | always present; working directory of the session, truncated to 200 characters |
| `title` | string \| null | always present; session title when known, truncated to 200 characters |
| `data` | object | event payload, see below; `{}` when nothing |

`data` by event:

| Event | `data` |
| --- | --- |
| `agent.stop` | `{"outcome": "ok" \| "failed" \| "interrupted"}`; a missing or other value becomes `"ok"` |
| `agent.ask` | `{"questions": [{"header": str, "question": str, "options": [str]}]}` |
| `permission.ask` | `{"tool": str \| null}` |
| others | `{}` |

Normalisation: a missing `header`/`question` is `""`; a missing `options` is
`[]`; an option that is an object contributes its `label` string when present,
else `""`; caps are 10 questions, 10 options per question, and 200 characters
per string; trailing questions are then dropped until the encoded line
(including the newline) is at most 8192 bytes. No field carries raw tool
payloads. A line still over 8192 bytes after dropping every question (for
example an enormous `session_id`) is not written; emit exits 0.

State stored as the last event of a session file:

| Latest `event` | Monitor state |
| --- | --- |
| `permission.ask` | `NEEDS-APPROVAL` |
| `agent.ask` | `NEEDS-ANSWER` |
| `turn.start`, `turn.resume`, `session.start` | `WORKING` |
| `agent.stop`, `data.outcome == "failed"` | `FAILED` |
| `agent.stop`, other outcome | `STOPPED` |
| `session.end` | `ENDED` |
| `WORKING` with `now - ts > 900` | `STALE` |

`NEEDS-APPROVAL` and `NEEDS-ANSWER` never become `STALE`; a later
`turn.resume`, `turn.start`, `agent.stop`, or `session.end` replaces them.

## Script config — `defaults.json` and `config.json`

Two files in `<config dir>` (`${XDG_CONFIG_HOME:-$HOME/.config}/agent-events`)
share this schema and are merged at read time:

| File | Owner | Source |
| --- | --- | --- |
| `defaults.json` | repo | symlink to `<repo>/hooks/agent-events.json` made by `setup.sh link` |
| `config.json` | user | a real file, or a symlink to `<overlay>/agent-events.json` made by `setup.sh link`; setup never creates it |

```json
{
  "total_timeout_s": 10,
  "scripts": {
    "agent.stop": [{"cmd": ["/home/me/bin/notify.sh", "stop"], "timeout_s": 5}],
    "agent.ask":  [{"cmd": ["/home/me/bin/notify.sh", "ask"]}]
  }
}
```

| Rule | Value |
| --- | --- |
| top level | object; `scripts` (object) and `total_timeout_s` (integer 1–60); unknown top-level keys ignored |
| key | a canonical event name (above); any other key is ignored |
| value | array of entries; empty array allowed |
| entry `cmd` | non-empty array of strings (argv, not shell); required; a bare `cmd[0]` (no `/`) resolves to `<config dir>/hooks/<cmd[0]>` when that file exists, else `PATH` |
| entry `timeout_s` | optional integer 1–60, default 5; a value failing any rule drops that script entry only |
| malformed file or `total_timeout_s` | that file is ignored whole and contributes no entries and no budget; the other file still applies; emit still exits 0 |
| merge, scripts | per event: the entries of `defaults.json` in order, then the entries of `config.json` in order; a missing file contributes none; the user config can add entries but cannot remove a default entry |
| merge, `total_timeout_s` | the value from `config.json` when that file is valid and sets it; else the value from `defaults.json` when that file is valid and sets it; else 10 |
| ordering | entries run in the merged array order from one emit call until the total budget is spent; a killed or failed entry does not stop later ones while budget remains |
| stdin | the record line, UTF-8, newline-terminated |
| env | `AGENT_EVENTS_TOOL`, `AGENT_EVENTS_EVENT`, `AGENT_EVENTS_SESSION` (the raw `session_id`) added |
| cwd | the state directory (deliberate: relative paths in `cmd` resolve there; the session's `cwd` is in the record) |
| output | child stdout and stderr go to `DEVNULL`; emit prints nothing |
