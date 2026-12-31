# MOD-0006 — monitor

**Purpose:** read the per-session state files and print one row per session
showing which sessions need the user.

**Must not do:** write anything; run scripts; talk to a tool's API; keep
state between runs.

**Dependencies:** reads the files MOD-0005 writes; no other module. Direction:
`agent-events.py monitor` → MOD-0006 → state directory.

**State owned:** none.

**Visibility:** public as `python3 scripts/agent-events.py monitor`.

## PROVIDES

### `monitor(argv) -> exit_code`

    agent-events.py monitor [--json]

| Field | Content |
| --- | --- |
| Purpose | derive and print the session table |
| Parameters | `--json`: print JSON array instead of the table |
| Returns | `0` always, including missing or empty state dir; `2` on an unknown option |
| Preconditions | none; an absent state dir is the empty result |
| Postconditions | stdout only; one row per session file with a valid record |
| Side effects | none |
| Context | blocks while reading files; one shot |
| Timing | linear in the number of state files; milliseconds for hundreds |

### `derive_state(last_record, now) -> state`

| Field | Content |
| --- | --- |
| Purpose | map a session's last valid record to its display state |
| Parameters | decoded record object, `now` epoch seconds |
| Returns | one of `NEEDS-APPROVAL`, `NEEDS-ANSWER`, `WORKING`, `FAILED`, `STOPPED`, `ENDED`, `STALE` |
| Preconditions | record carries `event`, `session_id`, integer `ts` |
| Postconditions | per IF-0009 state table; `STALE` replaces `WORKING` only, when `now - ts > 900`; `NEEDS-APPROVAL` and `NEEDS-ANSWER` are never stale |
| Side effects | none |

## REQUIRES

- State files written by MOD-0005 in the layout of IF-0009.
- `now` is the host clock; no env override.

## OWNS

- Row ordering, fixed column widths, truncation, and the `--json` field set
  (IF-0007).
- No clearing logic of its own: `NEEDS-*` clears when the next record
  (`turn.resume`, `turn.start`, `agent.stop`, `session.end`) arrives.

## INVARIANTS

1. No file is created, modified, or removed.
2. Every session file with at least one valid record contributes exactly one
   row.
3. A malformed or partial line is skipped; the last valid record wins.
4. A missing or empty state directory prints `no sessions` (or `[]`) and
   exits 0.

## ERRORS

| Code | Meaning |
| --- | --- |
| `0` | any read result, including unreadable files and a missing directory |
| `2` | unknown option |

## CONCURRENCY

Read-only. A file being appended to may end in a partial line; the reader
ignores an unparsable trailing line. A file unlinked by prune between listing
and opening is skipped.

## RESOURCES

- RAM: the row list plus one 64 KiB tail window per session file; a file that
  yields no valid record in its tail is read whole.
- No network, no child process.

## VERIFICATION

| Clause | Proof | Test | Level |
| --- | --- | --- | --- |
| REQ-EVT-009 state table, `turn.resume`, and WORKING-only 900 s stale threshold | E2E: fixture files with chosen `ts` (870 s / 930 s margins) | T-0301, T-0308 | host |
| REQ-EVT-010 order, fixed widths, truncation, `--json`, bad option exit 2 | E2E: exact stdout and JSON fields | T-0302, T-0298 | host |
| REQ-EVT-011 missing/empty state dir | E2E: stdout and exit 0 | T-0303 | host |
| Truncated last line skipped | E2E: append partial line after record | T-0296 | host |
