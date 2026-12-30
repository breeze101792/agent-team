# Feature — host-profile overrides

Status: implemented. Requirements: REQ-HOV-001…REQ-HOV-011 in
[../requirements.md](../requirements.md). Contract: IF-0002 in
[../../contracts/cli.md](../../contracts/cli.md). Decision:
[ADR-0009](../../architecture/decisions/ADR-0009-host-profile-overrides.md).

## Goal

A host profile may override any setting the general source sets, not only the
keys the renderer happens to list. The general file stays the shared default;
the host file wins on the keys it names, for all three tools: opencode, Claude
Code, and Codex.

Today `scripts/render-configs.py` rejects any opencode key outside
`model|provider|policies` and any claude key outside `env` (:153-154, :466,
:493), and Codex injects scalar lines at the `@@HOST_SCALARS@@` marker without
looking at what the general `codex/config.toml` already sets.

## Host-profile schema

Top level stays closed. The four keys are `pull`, `opencode`, `claude`,
`codex`; an unknown top-level key, or a tool section that is not an object,
exits 2 naming the key.

| Section | Accepted keys | Merge over |
| --- | --- | --- |
| `pull` | list of strings | — (unchanged) |
| `opencode` | any key of the opencode config | `opencode/opencode.jsonc` |
| `claude` | any key of the Claude Code settings file | `claude/settings.json` |
| `codex` | any key of the Codex config, at any table depth | `codex/config.toml` |

Shape checks that stay:

- `opencode.model` string, `opencode.provider` object, `opencode.policies`
  list of objects (each key checked only when present).
- `claude.env` is a string-to-string map (checked only when present).
- Codex has no shape check beyond what the merge and the TOML emitter accept
  (below).

Values:

| Value | opencode / claude | codex |
| --- | --- | --- |
| string, boolean, integer | yes | yes |
| float | yes, finite only | yes, finite only |
| array | any JSON array | array of scalars (string, integer, boolean, finite float); no array of objects, no nested array |
| object | yes, recurses | yes, recurses (a TOML table) |
| `null` | rejected, exit 2 | rejected, exit 2 |

`NaN` and `Infinity` are rejected in every section (exit 2 naming the key
path); the profile loader parses with `parse_constant` raising, so they never
reach the composed target.

`${NAME}` expansion is unchanged and applies to every string in every section,
including keys that are new to this feature.

## Merge rule

One rule for all three tools, the same `deep_merge` the renderer already has
(`render-configs.py:337`):

- two objects merge key by key, recursively;
- any other value replaces: a scalar replaces a scalar, an array replaces the
  whole array (a host `instructions` or `permissions.deny` must carry the full
  list);
- there is no delete syntax;
- an object where the general source has a non-object, or a non-object where
  the general source has an object, exits 2 naming the key path. The message
  names the path and the general source file.

Every key path in an error is printed as `codex.` (or `opencode.`,
`claude.`) followed by the dot-joined segments, a segment quoted with JSON
string syntax unless it matches `[A-Za-z0-9_-]+`.

## opencode and Claude Code

`compose_opencode` and `compose_claude` already deep-merge the whole section
(`:570-585`); only the key whitelist is removed. The opencode real-binary
verify (`--verify`, `verify_opencode`) is unchanged.

## Codex

The general `codex/config.toml` is heavily commented and hand-maintained, so
the renderer keeps the text and patches it, then proves the patch by parsing
the result.

### Compose

1. Parse the general text with `tomllib` to `general_doc`.
2. Check the host `codex` section against `general_doc` with the merge rules
   above to get `expected_doc`. Any type-class clash, `null`, non-finite float,
   or array of objects is exit 2 here, before any text is touched.
3. Scan `lines = text.split("\n")` into a key map. The scanner records, for
   every assignment and every table header, its key-path tuple, its line span,
   and whether it is a table header, a plain assignment, or an unlocatable
   owner (inline table, or a value whose span cannot be closed):
   - a table header line `[a.b]` or `[a."b c"]` sets the current table path and
     records a header at that path with its body span (header line through the
     line before the next header, or EOF); an array-of-tables header `[[a]]` is
     recorded as unlocatable;
   - an assignment line `key = value` records the path `current_table + key`
     (a dotted key contributes its segments) and its span: the line, extended
     while brackets are open or a multi-line string is unclosed. An inline
     table value (`a = { … }`) is recorded as an assignment whose children are
     unlocatable.
4. Walk the host `codex` section, depth first:
   - a path whose value in `general_doc` already equals the host value: leave
     the text alone;
   - a path that exists in `general_doc` and differs: rewrite the recorded
     span, keeping the original key text on the left of `=` and replacing the
     value with the TOML encoding of the host value. Comments above the line
     stay;
   - a path absent from `general_doc`: emit it (below);
   - a path in the host section that is a strict descendant of an unlocatable
     owner, or has no record in the key map: exit 2 naming the path and
     `keep this key as its own single-line assignment or a [table] header in
     codex/config.toml`.
5. Emission of new keys happens at the marker: the marker line is replaced by

   1. new top-level non-object keys, in the order they appear in the host
      `codex` section;
   2. one block per new table, in host-section order: `[path]`, then the
      table's non-object keys in host order, then a blank line, then its child
      tables recursively (each child as its own `[parent.child]` header
      block). All scalars of a table come before any child header. A table
      that has only child tables and no key of its own gets no header line of
      its own;
   3. `model_providers` is an ordinary table under this rule and stays last
      for the checked-in profiles, whose order it already ends.

   A new non-object key whose parent table has an own body in the general text
   (`[features]`, `[agents]`, `[sandbox_workspace_write]`, …) is instead
   inserted as one assignment line after that table's last assignment line.
   A parent that exists only implicitly (its name appears only as a prefix of
   deeper headers, e.g. `mcp_servers` today) has no own body, so a new child
   is emitted at the marker: a table block when it is an object, a `[parent]`
   header block when it is a scalar.
6. `developer_instructions`: the merged value is the host value when the host
   section sets it, else the general value. When the overlay `AGENTS.md` is
   present and non-empty, the value written is the merged value, a blank line,
   then the trimmed overlay text — overlay text is appended to whichever value
   won, never dropped. The single assignment is rewritten as one basic string.
   When the overlay text is present, the general assignment must be on one
   basic-string line as before; when it is absent, the assignment span is
   replaced whole. A value inserted by the host goes through the marker
   emission.
7. Marker: with a host profile the marker line is always replaced by the
   emitted block; when that block is empty the marker line is dropped and no
   note is written. Without a host profile the marker line becomes
   `CODEX_NO_HOST_NOTE` as today.
8. `check_marker_placement` (`:627`) runs when the emitted block contains any
   `[table]` header, not only when `model_providers` is present.
9. After composing, the renderer parses the body with `tomllib` and compares
   the result with `expected_doc` (including the `developer_instructions`
   value from step 6). An unequal document or a parse error exits 2 naming the
   first differing key path — the patch is never trusted, it is checked.

### TOML emitter

| Value | Encoding |
| --- | --- |
| string | `json.dumps` (JSON escapes are a TOML subset) |
| boolean | `true` / `false` |
| integer | `json.dumps` |
| finite float | `repr`-style `json.dumps` (`0.7`); `inf`, `nan` rejected earlier |
| array of scalars | `[a, b, c]` on one line; empty array `[]` |
| object | table header plus assignments; never an inline table in emitted text |
| key | bare when it matches `[A-Za-z0-9_-]+`, else `json.dumps` |

Error paths carry the full nested path, not just `codex.<key>`.

### Target mode and diff masking

`TARGET_MODES["codex"]` becomes `0o600`: a host profile may now put a
credential in `model_providers.<id>.http_headers`, `experimental_bearer_token`,
or `mcp_servers.<id>.env`. opencode and claude stay `0o600`.

`mask_line` masks any string literal whose value matches `SECRET_VALUE`
(`sk-`, `Bearer `, `ghp_`, `xox`) anywhere on a diff line — in a keyed
assignment, in an array element, or in a table value — in both double-quoted
and TOML single-quoted literals. A line that assigns to a credential-named key
(`SECRET_KEY`, which also matches a key whose last `_`-separated word is `key`
or `pat`, and names containing `cookie` or `dsn`) has every string literal in
its value masked, including inside an array; when that array's `[` is still
open, each continuation line until it closes has its string literals masked
too. Installed files keep the real value.

## Backward compatibility

Every profile checked in under `hosts/` and `tests/profiles/` sets only Codex
keys the general source does not define, so all of them are emitted at the
marker in the same order as before: the rendered `~/.codex/config.toml` is
byte-identical to the previous renderer, and `render --check` exits 0 against a
target installed by it. A profile with no `codex` section (such as
`hosts/opencode.jsonc`) still gets the `CODEX_NO_HOST_NOTE` line at the marker,
exactly as the old renderer wrote it. For opencode and claude the merge is
already what the renderer does; removing the whitelist changes no existing
output. An existing target whose mode is wrong (a `0644` codex target from the
previous renderer) is chmod-ed to the target mode on the next render even when
its text is unchanged.

## Edge cases

| Case | Result |
| --- | --- |
| host sets a key to the general's value | that key's text untouched (the marker block is still emitted or dropped by its own rule) |
| general `a.b = 1` (dotted key), host adds `a.c = 2` | exit 2 naming `codex.a.c` with the keep hint; a dotted-created namespace cannot take a `[table]` header |
| general `a = 1 # why`, host sets `a = 2` | `a = 2 # why` — a trailing inline comment on the rewritten line stays |
| host adds `features.new_flag = true` | inserted into the existing `[features]` body |
| host adds `mcp_servers.extra.command = "x"` | new `[mcp_servers.extra]` block at the marker |
| host overrides `agents.max_depth` | the existing `max_depth = 2` line is rewritten |
| host overrides `projects["/home/shaowu"].trust_level` | JSON `"projects": {"/home/shaowu": {"trust_level": …}}`; the quoted header is matched by parsed key path, not by text |
| host replaces `notify = […]` with a shorter array | whole array replaced |
| host sets `history = "off"` while general has `[history]` | exit 2, `codex.history`, object vs string |
| host sets `notify = [{"a": 1}]` | exit 2, `codex.notify` |
| general has `a = { b = 1 }`, host sets `a.b = 2` | exit 2, `codex.a.b`, unlocatable owner |
| host profile sets only in-place codex overrides | marker dropped, no no-host note |
| host profile has no `codex` section | marker replaced by the no-host note, as before |
| host sets `developer_instructions` and overlay `AGENTS.md` exists | host value, blank line, overlay text |
| host sets `claude.env.SECRET` or codex `…http_headers.Authorization` | masked in `--dry-run`/`--check`, real in target |
| opencode key typo, e.g. `autoupdates` | accepted by the renderer; opencode `--verify` reports it when it is `kind=invalid` |

## Acceptance criteria

| ID | Criterion | Test |
| --- | --- | --- |
| REQ-HOV-001 | Top-level keys stay `pull`/`opencode`/`claude`/`codex`; unknown top-level key or non-object section exits 2 naming the key | T-0049 |
| REQ-HOV-002 | `opencode` and `claude` accept any key; the section deep-merges over the general source: objects recurse, scalars and arrays replace; shape checks for `opencode.model`, `opencode.provider`, `opencode.policies`, `claude.env` stay | T-0253, T-0254 |
| REQ-HOV-003 | No delete; object/non-object clash exits 2 naming the key path and general source; `null`, `NaN`, `Infinity` exit 2 naming the key path | T-0255, T-0256 |
| REQ-HOV-004 | `codex` accepts any key: an existing assignment is rewritten in place (comments above and a trailing inline comment kept), a new key enters its existing table body, a new table is emitted at the marker | T-0257, T-0258, T-0259, T-0260 |
| REQ-HOV-005 | Codex emitter: string, 64-bit signed integer, boolean, finite float, array of scalars, tables; array of objects, nested arrays, `null`, non-finite floats, out-of-range integers, and lone-surrogate strings exit 2 naming the full path | T-0255, T-0264, T-0272 |
| REQ-HOV-006 | Composed codex text parses to exactly the deep-merged expected document; mismatch or parse error exits 2 naming the first differing path; an unlocatable general key (inline table, array-of-tables header, dotted-key namespace) exits 2 with the single-line message; nothing is written on any of these errors | T-0263, T-0261, T-0262 |
| REQ-HOV-007 | `developer_instructions`: general < host < overlay append, written as one TOML string | T-0265 |
| REQ-HOV-008 | All targets are `0600`, and an unchanged target with the wrong mode is chmod-ed; diff masks credential-shaped literals and all literals under a credential-named key, including array continuation lines; target keeps the real value | T-0266, T-0269 |
| REQ-HOV-009 | Existing profiles render byte-identical to the previous renderer and `--check` exits 0; marker dropped when a profile with a `codex` section emits nothing new; no-host note for a hostless render and for a profile with no `codex` section | T-0267, T-0268 |
| REQ-HOV-010 | Marker placement is checked whenever the emitted block contains a table header | T-0270 |
| REQ-HOV-011 | `${NAME}` expands in any string of any section, including new keys, and an unset variable exits 2 naming profile, key path, variable | T-0271 |

## Build checklist

Design docs live under `docs/`; the files below are outside it and belong to
`build`.

| File | Change |
| --- | --- |
| `scripts/render-configs.py` | drop `OPENCODE_KEYS`, `CLAUDE_KEYS`, and their `reject_unknown` calls; keep the per-key shape checks; reject `null`, non-finite numbers and object/non-object clashes in `validate_host` against the general source; reject `NaN`/`Infinity` in `parse_jsonc`; codex: TOML line scanner, patch-and-emit per "Codex" above, TOML emitter for floats/arrays/nested tables, expected-document check, generalized `check_marker_placement` and empty-block marker handling, `developer_instructions` precedence; `TARGET_MODES["codex"] = 0o600`; `mask_line` masks credential-shaped string literals anywhere on the line; error paths always full and nested |
| `tests/test_render.py` | block P cases T-0253…T-0272; T-0040 expects codex mode `0600` |
| `hosts/*.jsonc`, `tests/profiles/*.jsonc` | replace the header comment `A key the tool does not define is a mistake in this file, not a new setting.` with the new rule: a host key is one of that tool's own config keys and wins over the general source |
| `README.md` | host-profile section: any tool key accepted and wins; arrays replace; no delete; top-level keys unchanged; codex overrides general keys; `unknown keys … are errors` sentence updated |
| `docs/contracts/cli.md` | updated in this change (IF-0002 rows, codex mode) |
| `docs/testing/cases.md`, `trace.md` | updated in this change |

Not changed: top-level profile keys, `${NAME}` expansion, host-spec resolution
(IF-0001), marker text and label rules (IF-0002), overlay layout (IF-0005),
opencode verify behaviour, `link`, `pull`, `sync`, and `ui`.
