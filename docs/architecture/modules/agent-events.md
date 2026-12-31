# MOD-0005 — agent-events core (`emit`)

**Purpose:** turn one native tool hook payload into one canonical event record,
append it to the session's state file, and run the scripts mapped to it.

**Must not do:** block, approve, answer, or modify anything the agent sees;
hold a process open; start a service; touch the network; write outside the
state directory.

**Dependencies:** Python 3.11 stdlib only. Calls `MOD-0006 monitor` nothing;
`MOD-0006` reads what this module writes. `MOD-0007` spawns its CLI. Direction:
`MOD-0007` → `MOD-0005` → state directory; `MOD-0006` → state directory.

**State owned:** `${XDG_STATE_HOME:-$HOME/.local/state}/agent-events/*.jsonl`
and the directory itself; user script config read-only.

**Visibility:** public as `python3 scripts/agent-events.py emit`; installed by a
symlink at `~/.config/agent-events/agent-events.py`.

## PROVIDES

### `emit(argv, stdin) -> exit_code`

    agent-events.py emit --tool <opencode|claude|codex> --event <signal>

| Field | Content |
| --- | --- |
| Purpose | map, append, prune, run scripts for one tool signal |
| Parameters | `--tool`: tool name; `--event`: canonical name for `opencode`, native hook event name for `claude` and `codex`; stdin: one JSON object (empty = `{}`) |
| Returns | `0` always on the tool-facing path, including any data error; `2` only for CLI misuse (unknown tool, missing event, unknown subcommand); `--help` → `0` |
| Preconditions | none; missing state dir is created, missing config is valid |
| Postconditions | on a mapped event: exactly one record line appended (IF-0009) and the mapped scripts run in order; on an unmapped event: nothing written, nothing run |
| Side effects | appends a state file, unlinks state files older than 7 days, runs user scripts |
| Context | one process per hook call; not reentrant within one process; may block up to the sum of script timeouts |
| Timing | no scripts: under 50 ms typical; with scripts: bounded by `total_timeout_s` (default 10 s, max 60 s), which stays under the Claude Code 60 s hook timeout |

### `map_signal(tool, event, payload) -> Canonical | None`

| Field | Content |
| --- | --- |
| Purpose | pure mapping from the native signal to a canonical event plus its normalised `data` |
| Parameters | `tool`, `event`, decoded payload object |
| Returns | `(canonical, data)` per IF-0008 and the feature mapping tables, or `None` when unmapped |
| Preconditions | payload is a decoded JSON object (else `{}`) |
| Postconditions | `data` matches IF-0009; caps 10 questions, 10 options, 200-char strings; trailing questions dropped until the line is ≤ 8192 bytes; `agent.stop` outcome missing or invalid becomes `ok`; `SessionStart` source `compact`/`clear` returns `None` |
| Side effects | none |
| Context | pure; may be called anywhere in-process |

### `run_scripts(canonical, record, state_dir) -> None`

| Field | Content |
| --- | --- |
| Purpose | run the config's entries for one canonical event |
| Parameters | canonical event, record line, state dir (cwd for the child) |
| Returns | nothing; never raises to the caller |
| Preconditions | config already loaded; a malformed config yields an empty script list |
| Postconditions | every valid entry was started in list order until the total budget was spent; a timed-out child was killed; child stdout and stderr were discarded (`DEVNULL`); a forked grandchild is not killed |
| Side effects | arbitrary user scripts; this module makes no assumption about them |
| Context | blocks the caller up to `total_timeout_s` |

## REQUIRES

- `render-configs.py` renders the hook entries into `~/.claude/settings.json`
  and `~/.codex/config.toml` (IF-0008); this module assumes they exist.
- `setup.sh link` creates the `~/.config/agent-events/agent-events.py`
  symlink (REQ-EVT-015).

## OWNS

- Record schema enforcement (IF-0009), session-id sanitisation, pruning, script
  dispatch, the user config file's read rules.

## INVARIANTS

1. A tool-facing call never prints to stdout or stderr.
2. One mapped call appends exactly one line; an unmapped call appends none; a failed append appends none and prunes nothing.
3. A record line contains no raw native payload, only IF-0009 fields, and is at most 8192 bytes.
4. Nothing outside the state directory is written or removed.
5. A script's failure, timeout, or output never changes the exit code.

## ERRORS

| Code | Meaning |
| --- | --- |
| `0` | every tool-facing path, mapped or not, including malformed stdin/JSON/config/state dir |
| `2` | CLI misuse: unknown `--tool`, missing `--event`, missing `--tool`, unknown subcommand |
| `0` (`--help`) | usage printed |

No other exit code is produced. Internal errors are swallowed, never reported
through the exit code.

## CONCURRENCY

One process per hook call, several tools concurrently. Each record is one
`write` in `O_APPEND` mode to a per-session file and is at most 8192 bytes
(IF-0009 cap). Sessions emit sequentially, so same-file concurrency is rare;
two concurrent appends of that size may still interleave, and a reader skips a
spliced or partial line and uses the last valid record. Two session ids that
sanitise to the same name share one file (documented limitation). Prune uses
`unlink` on files older than 7 days; a racing reader may see ENOENT and skips
it. No lock is taken.

## RESOURCES

- RAM: one parsed payload and one record, a few KiB; no retained state.
- Stack/heap: Python defaults; no recursion over payload depth beyond
  `json.loads`.
- File descriptors: one state file, one child at a time.
- No network.

## VERIFICATION

| Clause | Proof | Test | Level |
| --- | --- | --- | --- |
| REQ-EVT-001 mapping per tool, unmapped no write | E2E: run emit with recorded payloads | T-0290–T-0293 | host |
| REQ-EVT-002 record fields, normalisation caps, 8 KiB line | E2E: read appended JSONL | T-0290, T-0294 | host |
| REQ-EVT-003 path and session sanitisation | E2E: inspect state dir | T-0295 | host |
| REQ-EVT-004 append and reader skip of bad line | E2E: two emits, truncated line, monitor | T-0296 | host |
| REQ-EVT-005 fail-open, silent, observe-only | E2E: bad stdin, unwritable dir, bad config; child stdout silence in T-0300 | T-0297, T-0300 | host |
| REQ-EVT-006 CLI misuse | E2E: exit code and stderr | T-0298 | host |
| REQ-EVT-007 prune | E2E: mtime fixtures | T-0299 | host |
| REQ-EVT-008 script dispatch, order, env, timeout, total budget, output discarded | E2E: scripts writing a log file and echoing to stdout/stderr | T-0300 | host |
| REQ-EVT-016 installed command exit 0 without the script | E2E: extract command from rendered config, run via `sh -c` | T-0306 | host |
| Install symlink and hook entries | E2E: link/render tree | T-0304, T-0305 | host |
| Real tool hook firing latency | unverified — no tool binary in the suite | — | manual (`deploy.md`) |
