# MOD-0007 — OpenCode event adapter (`opencode/plugins/agent-events.ts`)

**Purpose:** capture OpenCode signals that have no Stop hook — the `question`
tool call, `session.execution.*`, `session.created`/`deleted`,
`permission.asked`/`replied`, `form.replied`/`cancelled` — and hand each to
MOD-0005's CLI.

**Must not do:** modify tool input or output, reject a tool, push to the
context, or fail the tool when `emit` fails. No state of its own.

**Dependencies:** OpenCode V2 plugin API (`@opencode/plugin`); spawns
`python3 $HOME/.config/agent-events/agent-events.py emit --tool opencode
--event <canonical>` (MOD-0005). Direction: OpenCode server → this module →
MOD-0005.

**State owned:** none.

**Visibility:** internal to OpenCode; installed at
`~/.config/opencode/plugins/agent-events.ts` by `setup.sh link`.

## PROVIDES

### Load-time registration

| Field | Content |
| --- | --- |
| Purpose | register the tool hook and the event subscription on plugin load |
| Registers | `ctx.tool.hook("execute.before", …)` for `event.tool === "question"`; `ctx.event.subscribe({ types: ["session.created", "session.deleted", "session.execution.started", "session.execution.succeeded", "session.execution.failed", "session.execution.interrupted", "permission.asked", "permission.replied", "form.replied", "form.cancelled"] })` |
| Returns | plugin setup result; the subscription is stopped on plugin unload |
| Preconditions | OpenCode exposes `ctx.tool.hook` and `ctx.event.subscribe` (V2 server plugin API) |
| Postconditions | each listed signal spawns exactly one `emit` process |
| Side effects | child processes; no OpenCode state changed |
| Context | tool hook callback must return without waiting for `emit` |
| Spawn | `spawn("python3", [script, "emit", "--tool", "opencode", "--event", <canonical>], { stdio: ["pipe", "ignore", "ignore"], detached: true })`, then `child.unref()`, inside a try/catch; a spawn error is swallowed; the payload object is written to the child's stdin |
| Timing | callback returns immediately after spawning; no await of the child |

### Emit payloads

| Signal | `emit --event` | Payload object |
| --- | --- | --- |
| `execute.before`, tool `question` | `agent.ask` | `session_id`, `cwd`, `data.questions` from the tool input (`header`, `prompt` or `question`, `options`) |
| `session.created` | `session.start` | `session_id`, `cwd`, `title`, `parent_id` |
| `session.execution.started` | `turn.start` | `session_id` |
| `session.execution.succeeded` | `agent.stop` | `session_id`, `data.outcome = "ok"` |
| `session.execution.failed` | `agent.stop` | `session_id`, `data.outcome = "failed"` |
| `session.execution.interrupted` | `agent.stop` | `session_id`, `data.outcome = "interrupted"` |
| `session.deleted` | `session.end` | `session_id` |
| `permission.asked` | `permission.ask` | `session_id`, `data.tool` when the event names one |
| `permission.replied` | `turn.resume` | `session_id` |
| `form.replied`, `form.cancelled` | `turn.resume` | `session_id` |

Payload keys follow IF-0008 "OpenCode": the object is `{session_id, cwd,
title, parent_id, data}`; the plugin sends `session_id` (from `sessionID`),
never `sessionID`.

## REQUIRES

- MOD-0005 at `$HOME/.config/agent-events/agent-events.py`; a missing script
  makes the spawn fail, which is swallowed.
- The OpenCode event subscription API documented at
  `opencode.ai/docs/build/plugins/server` (2026-12-31). `session.idle` is not
  subscribed (reported not emitted, opencode issue #55358).

## OWNS

- The OpenCode signal → canonical event mapping (MOD-0005 treats an
  `opencode` emit as already canonical).

## INVARIANTS

1. No callback throws and no tool call is denied, rewritten, or delayed by
   waiting on `emit`; `stdio: ["pipe", "ignore", "ignore"]`, `detached`, and `unref()` keep the
   child from holding the server's handles or pipes.
2. One signal spawns one child; a failed spawn is ignored.
3. Nothing is buffered: each signal is sent as it happens.

## ERRORS

No error surfaces to OpenCode. Spawn failures and child exit codes are
ignored.

## CONCURRENCY

Callbacks may run concurrently; each spawns an independent child. No shared
mutable state in the plugin.

## RESOURCES

- Code: one small TS file, no package install.
- Children: one short-lived `python3` per event; detached from the callback.

## VERIFICATION

| Clause | Proof | Test | Level |
| --- | --- | --- | --- |
| Plugin file present and linked with the other plugins | E2E: `setup.sh link` tree | T-0305 | host |
| Signals, tool filter, payload key `session_id`, spawn options in the source | inspection: the ten event types, `question` filter, and spawn options are present | T-0305 | host |
| No callback blocks or modifies the tool at runtime, and real signal firing in a running OpenCode | unverified by the suite — no OpenCode binary in it | — | manual (`deploy.md`) |
