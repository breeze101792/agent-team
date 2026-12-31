# Feature — agent events, monitor, and hook scripts

Status: implemented. Requirements: REQ-EVT-001…REQ-EVT-019 in
[../requirements.md](../requirements.md). Contracts: IF-0007, IF-0008 in
[../../contracts/cli.md](../../contracts/cli.md); IF-0009 in
[../../contracts/schemas.md](../../contracts/schemas.md). Decision:
[ADR-0011](../../architecture/decisions/ADR-0011-agent-events.md).

## Goal

Three coding agents — OpenCode, Claude Code, Codex CLI — each fire hooks at
their own lifecycle points with their own payload shapes. This feature turns
those into one small event stream that triggers the user's own shell scripts,
and a `monitor` command that shows every session's state at a glance: working,
needs approval, needs answer, stopped, failed, stale, ended.

There is no daemon. Each tool's native hook calls one static script,
`scripts/agent-events.py emit`. That script appends the event to a per-session
JSONL file, then runs the scripts the config maps to it. `monitor` is a second
subcommand of the same script; it only reads the JSONL files.

Observe-only: emit never blocks, answers, approves, or edits anything the
agent sees.

## Canonical events (v1)

| Event | Meaning | `data` |
| --- | --- | --- |
| `session.start` | session opened or resumed | `{}` |
| `turn.start` | a turn started (prompt submitted / execution started) | `{}` |
| `turn.resume` | a tool finished after an ask; the agent is working again | `{}` |
| `agent.stop` | a turn ended | `outcome`: `ok` \| `failed` \| `interrupted` |
| `agent.ask` | the agent asks the user a question | `questions`: `[{header, question, options:[str]}]` |
| `permission.ask` | the agent needs the user's approval for a tool | `tool`: string \| null |
| `session.end` | session closed | `{}` |

`questions` is normalised: each entry has `header`, `question`, and `options`
as a list of option labels only. Missing fields become `""` or `[]`. Caps: at
most 10 questions, 10 options each, every string 200 characters; the trailing
questions are dropped until the encoded line is at most 8192 bytes (IF-0009).
A 200-character cap on `cwd` and `title` plus the question caps keeps a record
under 8 KiB, so one append is one small write; a line still over the limit is
not written.

## What clears a needs state

`NEEDS-APPROVAL` and `NEEDS-ANSWER` mean "the last thing that happened is the
agent waiting for you". They are cleared by the next event that shows the
agent working again — `turn.resume` — and by any later `turn.start`,
`agent.stop`, or `session.end`. `turn.resume` comes from the tool completing
the call after the ask:

| Tool | `turn.resume` signal |
| --- | --- |
| Claude Code | `PostToolUse` hook (any tool) |
| Codex CLI | `PostToolUse` hook (any tool) |
| OpenCode | `permission.replied`, `form.replied`, or `form.cancelled` event |

`STALE` replaces only `WORKING`; `NEEDS-APPROVAL` and `NEEDS-ANSWER` never
go stale, because a window waiting for the user is exactly what the monitor
must keep showing while the user is away.

## Per-tool mapping

### OpenCode

Captured by the plugin `opencode/plugins/agent-events.ts` (MOD-0007), which
subscribes to the OpenCode event stream and to the tool hook, and spawns
`emit` per signal. OpenCode has no Stop hook; `session.execution.*` supplies
turn end (researcher, 2026-12-31: `opencode.ai/docs/build/plugins/server`,
`opencode.ai/openapi.json`). `session.idle` is not used: issue #55358 reports
it is not emitted in V2.

| OpenCode signal | Canonical |
| --- | --- |
| `session.created` event | `session.start` |
| `session.execution.started` event | `turn.start` |
| `session.execution.succeeded` event | `agent.stop`, outcome `ok` |
| `session.execution.failed` event | `agent.stop`, outcome `failed` |
| `session.execution.interrupted` event | `agent.stop`, outcome `interrupted` |
| `session.deleted` event | `session.end` |
| `permission.asked` event | `permission.ask` |
| `permission.replied`, `form.replied`, `form.cancelled` events | `turn.resume` |
| tool hook `execute.before`, `event.tool == "question"` | `agent.ask` |

The server loads the plugin once per location, and every instance receives the
whole server event stream. An instance emits only events whose session
`location.directory` equals its own `ctx.location.directory`. The session's
`cwd` and `title` come from `ctx.session.get({sessionID})` (`location.directory`
and `title`), because `session.execution.*` events carry no directory and the
title is set after `session.created`; when the lookup fails, the event's own
location and the last known session values are used.

### Claude Code

Native hook events configured in `claude/settings.json` (IF-0008 "Hook
wiring"). Each runs `emit --tool claude --event <HookName>` with the hook JSON
on stdin.

| Claude hook | Canonical |
| --- | --- |
| `SessionStart` with `source` in `startup`, `resume`, `fork` | `session.start` |
| `SessionStart` with `source` `compact` or `clear` | none (no write) |
| `UserPromptSubmit` | `turn.start` |
| `Stop` | `agent.stop`, outcome `ok` |
| `StopFailure` | `agent.stop`, outcome `failed` |
| `Interrupt` | `agent.stop`, outcome `interrupted` |
| `PreToolUse` matcher `AskUserQuestion` | `agent.ask` |
| `PermissionRequest` | `permission.ask` |
| `PostToolUse` (any tool) | `turn.resume` |
| `SessionEnd` | `session.end` |

### Codex CLI

Native hooks configured in `codex/config.toml`. Codex requires hook trust:
the user reviews and trusts the entries with `/hooks` once per change
(`deploy.md`).

| Codex hook | Canonical |
| --- | --- |
| `SessionStart` with `source` in `startup`, `resume`, `fork` | `session.start` |
| `SessionStart` with `source` `compact` or `clear` | none (no write) |
| `UserPromptSubmit` | `turn.start` |
| `Stop` | `agent.stop`, outcome `ok` |
| `Interrupt` | `agent.stop`, outcome `interrupted` |
| `PreToolUse` matcher `^request_user_input$` | `agent.ask` |
| `PermissionRequest` | `permission.ask` |
| `PostToolUse` (any tool) | `turn.resume` |
| `SessionEnd` | `session.end` |

Known gaps (assumptions, not bugs in emit):

- Codex has no `StopFailure` hook, so a failed Codex turn is not reported
  (RISK-EVT-1).
- `request_user_input` is not named in Codex's hooks documentation; the name
  comes from the Codex source and is mode-gated (Plan mode by default)
  (researcher, 2026-12-31) (RISK-EVT-1).
- Codex payload field names are assumed to match Claude Code's (RISK-EVT-4).
- Claude Code `Interrupt` needs version 2.1.335+; Codex hooks need a version
  with stable hooks (0.124.0+).
- `PostToolUse` fires once per tool call, so a busy session appends one
  `turn.resume` record per tool call. Emit still exits silently.

## `emit`

```
agent-events.py emit --tool <opencode|claude|codex> --event <signal>
```

Input: one JSON object on stdin, the tool's native payload (or the object the
OpenCode plugin sends). `emit` maps `(tool, signal, payload)` to zero or one
canonical record, appends it, prunes old state files, then runs the configured
scripts.

| Step | Rule |
| --- | --- |
| map | unknown signal, unmapped tool, unmapped tool name inside a matcher event, or ignored `SessionStart` source → exit 0, write nothing, run nothing |
| record | one JSON object per line, terminated by `\n`, schema IF-0009, encoded line ≤ 8192 bytes |
| state file | `${XDG_STATE_HOME:-$HOME/.local/state}/agent-events/<tool>-<session>.jsonl`; `<session>` is the payload session id with every character outside `[A-Za-z0-9._-]` replaced by `_`, first 100 characters kept, or `unknown` when absent/empty |
| append | one `write` in append mode; no lock; a partial last line is ignored by readers |
| prune | after a successful append, unlink `*.jsonl` in the state dir older than 7 days (mtime); ignore errors; a failed append prunes nothing |
| scripts | read `defaults.json` then `config.json` in `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/` (IF-0009), each validated on its own; for the canonical event, run the default entries then the user entries in list order within a total budget (`total_timeout_s` from `config.json` when set, else `defaults.json`, else 10; range 1–60) |
| script I/O | `argv` from the entry; a bare `cmd[0]` (no `/`) is resolved to `<config dir>/hooks/<cmd[0]>` when that file exists, else left to `PATH`; stdin = the record line; env adds `AGENT_EVENTS_TOOL`, `AGENT_EVENTS_EVENT`, `AGENT_EVENTS_SESSION` (the raw session id); cwd = the state directory (deliberate; the session's `cwd` is in the record) |
| script limit | a script is killed at its `timeout_s` (default 5, 1–60); once the total budget is spent no further script starts; child stdout and stderr are discarded (`DEVNULL`), exit status ignored; a forked grandchild is not killed |
| hook timeout context | Claude Code command hooks default to 60 s; the default total budget of 10 s stays under it, so a slow script does not make the tool report a hook timeout |
| failure | any error — unreadable or malformed stdin, unwritable state dir, bad config — is swallowed: exit 0, nothing on stdout or stderr, the tool is unaffected |
| misuse | unknown `--tool`, missing `--event`, an unknown subcommand → exit 2 with a message; `--help` → exit 0 |

`emit` prints nothing on its tool-facing path because Claude Code and Codex
interpret some hook output as a decision; observe-only means no output at all.
The installed hook command also guards the shell path: it ends in
`>/dev/null 2>&1 || true`, so a missing script or an interpreter error still
exits 0 (IF-0008).

## `monitor`

```
agent-events.py monitor [--json]
```

Reads every `*.jsonl` in the state directory, takes the last valid record of
each file, and prints one row per session.

| Latest event | State |
| --- | --- |
| `permission.ask` | `NEEDS-APPROVAL` |
| `agent.ask` | `NEEDS-ANSWER` |
| `turn.start`, `turn.resume`, `session.start` | `WORKING` |
| `agent.stop` outcome `failed` | `FAILED` |
| `agent.stop` outcome `ok` or `interrupted` | `STOPPED` |
| `session.end` | `ENDED` |

A session whose last event is `WORKING` and older than 900 s shows `STALE`
instead. `NEEDS-APPROVAL` and `NEEDS-ANSWER` never become `STALE`. There is no
crash event in any tool; that timeout is how a killed session is shown.

Sort order: `NEEDS-APPROVAL`, `NEEDS-ANSWER`, `WORKING`, `FAILED`, `STOPPED`,
`STALE`, `ENDED`; inside a state, newest record first, then session id.

Text output: a header row and one row per session, each column left-aligned
and padded to its width, separated by two spaces (IF-0007 has the exact
format):

```
STATE           TOOL      SESSION   AGE    DIR                                       TITLE
NEEDS-ANSWER    opencode  a1b2c3d4  12s    /mnt/projects/tool                        Which tools should the hook cover?
```

- `SESSION`: first 8 characters of the session id.
- `AGE`: compact duration `45s`, `4m`, `2h`, `3d`, floor units, next unit at 60.
- `DIR`: the record's `cwd`, truncated from the left to 40 characters
  including a leading `…`.
- `TITLE`: the first question's text for `agent.ask`, else the record's
  `title`, else `-`; truncated to 40 characters including a trailing `…`.
- `--json` prints one JSON array of `{state, tool, session_id, ts, age_s,
  cwd, title, event, data}`; exit 0.
- An empty or missing state directory prints `no sessions` (text) or `[]`
  (JSON), exit 0. An unknown option exits 2.

## Install

| Piece | Installed by | Path |
| --- | --- | --- |
| `scripts/agent-events.py` | `setup.sh link` (always, every tool set) | symlink at `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py`; the directory is created when missing; a foreign existing entry follows the IF-0001a link rules |
| Claude hooks | `setup.sh link`/`render` from source `claude/settings.json` | `~/.claude/settings.json` |
| Codex hooks | `setup.sh render` from source `codex/config.toml` | `~/.codex/config.toml` |
| OpenCode plugin | `setup.sh link` from `opencode/plugins/agent-events.ts` | `~/.config/opencode/plugins/agent-events.ts` |
| shipped hook scripts | `setup.sh link` from `<repo>/hooks/<name>`, `*.json` excluded | `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/hooks/<name>` |
| overlay hook scripts | `setup.sh link` from `<overlay>/hooks/<name>`, `*.json` excluded | `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/hooks/<name>` |
| default event config | `setup.sh link` from `<repo>/hooks/agent-events.json` | `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/defaults.json` (symlink) |
| overlay event config | `setup.sh link` from `<overlay>/agent-events.json` | `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/config.json` (symlink) |
| user script config | the user | `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/config.json` |

Hook scripts follow the overlay rules of IF-0005:

- `<repo>/hooks/<name>` and `<overlay>/hooks/<name>` are flat symlinks into
  `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/hooks/<name>` on every link, never group-filtered;
  an entry whose name ends in `.json` is a config, not a hook: it is not linked
  into `hooks/` and takes no part in the collision scan;
  `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/` and its `hooks/` directory are created when
  missing; a missing `<repo>/hooks/` or `<overlay>/hooks/` is a no-op.
- A repo hook and an overlay hook with the same name: the scan runs before
  anything is linked and exits 1 with `Custom hook name collision: <name>`,
  writing nothing (same rule as custom skills).
- `<repo>/hooks/agent-events.json` is linked to `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/defaults.json`
  on every link. It is the shipped default config; a foreign file or symlink at
  that destination follows IF-0001a.
- `<overlay>/agent-events.json` is linked to `${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/config.json`
  when it exists; when absent, a symlink there pointing under `<overlay>` is
  removed and a real file or foreign symlink is left untouched (the AGENTS.md
  pattern).
- Destination rules otherwise follow IF-0001a.

Setup never creates a config file: `defaults.json` is a symlink to the repo
file and `config.json` exists only when the user or the overlay provides it.
The shipped default makes `notify.sh` run on a fresh install with no
`config.json`. `--dry-run` reports every hook, config, and script symlink and
writes nothing.

Group filter note: like `agent-identity`, the OpenCode plugin belongs to no
skill group, so a `--group` link that filters plugins drops it (existing
pinned behaviour, T-0080/T-0081). Claude and Codex hook entries are in their
config files and are not group-filtered.

## Shipped hook — `hooks/notify.sh`

The repo ships one hook script, `hooks/notify.sh` (POSIX sh), for `agent.stop`,
`agent.ask`, and `permission.ask`. It reads the record on stdin and notifies
through the first available backend:

| Order | Backend | Condition |
| --- | --- | --- |
| 1 | macOS `osascript` `display notification` | `osascript` on `PATH` |
| 2 | Linux `notify-send` (Ubuntu GNOME, sway with mako/swaync) | `notify-send` on `PATH` |
| 3 | terminal title via OSC 0 on `/dev/tty` | always the fallback |

`AGENT_NOTIFY_BACKEND` (`osascript` \| `notify-send` \| `tty` \| `none`) forces
one backend. The notification has three lines:

| Line | Content |
| --- | --- |
| title | `<Tool> — <label>`, for example `OpenCode — Needs answer`; the tool names are `OpenCode`, `Claude Code`, and `Codex` (another tool id is shown as is); the label is `Stopped`, `Failed`, `Interrupted`, `Needs answer`, or `Needs approval` |
| subtitle | the project folder: the basename of `cwd`'s `git rev-parse --show-toplevel` when `cwd` is in a git repository, else the basename of `cwd`, else empty; when the record has a `title` and the body is not that title, the subtitle is `<project> · <title>` |
| body | `agent.ask`: the first question, else the header; `agent.stop`: the session title, else `cwd`, else the event name; `permission.ask`: `<tool>: <cwd>` with the tool name from `data.tool` when present, else `cwd`; an empty result falls back to the session title, then `cwd`, then the event name |

The Linux `notify-send` summary is `<title> — <subtitle>` (or `<title>` alone
with no subtitle), and the terminal-title fallback uses the same string. The
macOS backend passes the three lines as title, subtitle, and body. The script
never writes stdout or stderr and always exits 0.

It is linked to `~/.config/agent-events/hooks/notify.sh` by `setup.sh link`,
and registered by the shipped default config `<repo>/hooks/agent-events.json`:

```json
{
  "scripts": {
    "agent.stop":      [{"cmd": ["notify.sh"]}],
    "agent.ask":       [{"cmd": ["notify.sh"]}],
    "permission.ask":  [{"cmd": ["notify.sh"]}]
  }
}
```

That file is installed as `~/.config/agent-events/defaults.json`. A user or
overlay `agent-events.json` installed as `config.json` is merged after it: for
each event the default entries run first and the user entries follow; the user
config can add entries but cannot remove a default entry. Write `config.json`
directly, or put `agent-events.json` at the overlay root (linked by setup).

## Risks

| ID | Risk |
| --- | --- |
| RISK-EVT-1 | Codex's hooks documentation does not name `request_user_input` and has no `StopFailure` event; a Codex `agent.ask` or a failed-turn record may be absent on some versions or modes. Verified by the manual check in `deploy.md`; no suite case depends on it. |
| RISK-EVT-2 | The installed hook command is a shell string (`$HOME`, `|| true`). Claude Code runs hook commands through a shell; Codex is assumed to (not established). If Codex execs the string without a shell, the command fails; the manual check in `deploy.md` covers it. |
| RISK-EVT-3 | OpenCode's `question` tool input shape (field name `prompt` vs `question`, option objects with `label`) comes from OpenCode source, not a stable published schema. The normaliser accepts `prompt` or `question` and string or `{label}` options; a different shape yields `questions: []`. |
| RISK-EVT-4 | Codex hook payload field names are assumed to equal Claude Code's (`session_id`, `cwd`, `tool_name`, `tool_input`). A differing name yields `session_id: unknown` and one shared `codex-unknown.jsonl` row. `deploy.md` has a step to capture one real payload per Codex hook event. |

## Failure and recovery

- `emit` cannot fail the agent: every internal error exits 0 with no output,
  and the installed command forces exit 0 even when Python cannot start.
- A hook script that hangs is killed at its `timeout_s`; the total budget stops
  the rest; a killed script does not stop later ones while budget remains.
- A corrupt or truncated last line of a state file is skipped by `monitor`;
  the earlier valid line is the session's state.
- Deleting the state directory is safe: the next event recreates it.
- Two session ids that sanitise to the same name share one state file and the
  monitor shows the last writer only; ids are truncated to 100 characters.
