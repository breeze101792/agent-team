# ADR-0011 — agent events by a static emit script, no daemon

Status: design. Spec:
[../../requirements/features/agent-events.md](../../requirements/features/agent-events.md).

## Context

Three coding agents each fire hooks with their own event names and payloads:
OpenCode through a plugin (`ctx.tool.hook`, `ctx.event.subscribe`), Claude Code
and Codex through configured `command` hooks. The user wants two things from
them: run a shell script when an agent stops a turn or asks a question, and
see which of several sessions needs attention (approval or an answer).

The initial idea was a local daemon that receives events and fans them out to
a monitor and scripts. That adds a process to start, a socket, and a failure
mode where the daemon is down and scripts silently do not run.

Facts established 2026-12-31 (researcher):
- Claude Code and Codex hooks are `command` handlers: the tool already runs an
  arbitrary local program per event, with the payload on stdin
  (`code.claude.com/docs/en/hooks`; Codex hooks doc).
- OpenCode has tool hooks (`execute.before` for the `question` tool) and an
  event stream (`session.execution.*`, `permission.asked`); it has no Stop
  hook, and `session.idle` is reported not emitted (opencode issue #55358).
- Claude Code exposes no query API for session state; a monitor can only learn
  from what the hooks wrote.
- None of the three reports a crash, so "stale" must be a timeout.

## Decision

- **No daemon.** One static script, `scripts/agent-events.py`, with two
  subcommands: `emit` (called by each tool's hook) and `monitor` (run by hand).
- **`emit` is the adapter.** Each tool's hook command calls
  `python3 "$HOME/.config/agent-events/agent-events.py" emit --tool <tool>
  --event <signal>`; the script maps the native signal to a canonical event,
  appends a JSON line, and runs the user's mapped scripts. Nothing stays
  resident.
- **State is files, not a service.** One append-only JSONL file per session at
  `${XDG_STATE_HOME:-$HOME/.local/state}/agent-events/<tool>-<session>.jsonl`,
  one record per event, `O_APPEND`. The latest record is the session state.
  `monitor` reads the files; it is one-shot and prints a table or JSON.
- **Scripts are config, not code.** `~/.config/agent-events/defaults.json`
  (repo default) and `config.json` (user) map canonical event names to ordered
  argv entries with a timeout; the two are merged per event, defaults first.
  `emit` runs them synchronously, kills on timeout, ignores exit status.
- **Observe-only and fail-open.** `emit` exits 0 and prints nothing on every
  error, and the installed hook command wraps it with `>/dev/null 2>&1 || true`
  so even a missing script or a failed interpreter exits 0; it never blocks,
  approves, answers, or rewrites tool input or output.
- **A needs state clears on the next working signal.** `PostToolUse` (Claude,
  Codex) and `permission.replied`/`form.replied`/`form.cancelled` (OpenCode)
  emit `turn.resume` → `WORKING`; `STALE` applies only to `WORKING`, so a
  session waiting on the user stays on top of the monitor.
- **OpenCode needs a small plugin.** `opencode/plugins/agent-events.ts` is the
  adapter for OpenCode signals; it spawns `emit` and ignores its result.
- **Install through the existing paths.** Hook entries live in
  `claude/settings.json` and `codex/config.toml` sources; the plugin is linked
  with the other plugins; `setup.sh link` adds the
  `~/.config/agent-events/agent-events.py` symlink.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Local daemon with an ingest socket | Needs starting and supervising; a dead daemon breaks both scripts and monitor; the tools' own hooks already run commands, so no socket is needed |
| SQLite state | Concurrent writers from several tool processes need locking and a schema migration path; JSONL append is one atomic write per event and greppable |
| One state file for all sessions | Write contention and lost updates; one file per session is independent |
| Poll OpenCode/Codex APIs from a dashboard process | Claude Code has no query API; a long-lived poller is the daemon again |
| Run scripts detached / asynchronously | Ordering between a script and the next event becomes non-deterministic, and the test cannot assert it; `emit` with a short per-script timeout is bounded instead |
| Block or deny tools from the hook | Out of scope: blocking policy belongs to the tools' permission rules; this is a monitor and notification system |
| A single dispatcher config shared with Claude/Codex hook files | Would duplicate the tool config render and drift; each tool already owns its hook file |

## Consequences

- No process to manage; events flow as long as the tool is installed and its
  hook trusted.
- Claude Code and Codex hook latency includes the user scripts' runtime. A
  total budget (`total_timeout_s`, default 10 s) bounds one emit and stays
  under the Claude Code 60 s hook timeout; keep scripts short.
- `PostToolUse` fires per tool call, so a session appends one `turn.resume`
  record per tool call.
- The monitor is only as live as the file's last event: a session killed with
  no end event shows `STALE` after 900 s, then is pruned after 7 days.
- Codex hooks need a one-time `/hooks` trust review after each change; a
  changed hook is skipped until trusted.
- Codex failed turns and Codex `request_user_input` (Plan-mode gated) are
  best-effort: the event names are not all documented by Codex (RISK-EVT-1).
- The OpenCode plugin is dropped by a `--group` link like `agent-identity`
  (existing pinned behaviour); a group-filtered link loses OpenCode events
  until a full link runs.
