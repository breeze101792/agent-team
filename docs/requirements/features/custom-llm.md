# Feature — host-local overlay (`../custom_llm`)

Status: implemented; hooks addition design. Requirements: REQ-OVL-001…REQ-OVL-014 in
[../requirements.md](../requirements.md). Contract: IF-0005 in
[../../contracts/cli.md](../../contracts/cli.md). Decisions:
[ADR-0007](../../architecture/decisions/ADR-0007-custom-overlay.md),
[ADR-0008](../../architecture/decisions/ADR-0008-overlay-host-profiles.md).

## Goal

Let one machine carry its own system-prompt text, its own skills, and its own
host profiles in a standalone folder that is not part of this repository. Every
`setup.sh link --host <host>` reads the folder, installs the prompt into all
three tools' system prompt, and links the skills beside the shared ones; the
host profile lookup reads `<overlay>/hosts/` before the repo's `hosts/`.

The folder has no dependency on this repository: it can be its own git repo,
moved, copied between machines, or absent. The repository still works when the
folder does not exist.

## Folder layout

The overlay directory is resolved in this order:

1. `--custom-dir DIR` — `render-configs.py` only (IF-0005)
2. `$CUSTOM_LLM_DIR` — when set and non-empty
3. `<repo>/../custom_llm` — the default (`setup.sh` lives in `<repo>`)

The chosen path is normalised to an absolute path with `..` collapsed before
it is read or linked, so link targets never contain `..` and a relative value
is taken against the command's working directory. `setup.sh` resolves the
overlay once and passes it to `render-configs.py` as `--custom-dir`; the two
processes therefore always agree on the folder, even through a symlinked repo
checkout.

```
custom_llm/
├── AGENTS.md                 optional: extra system-prompt text
├── skills/
│   └── <name>/
│       └── SKILL.md          one directory per skill, same shape as skills/<group>/<skill>
├── hosts/
│   └── <name>.jsonc          optional: machine-local host profile, same schema as hosts/<name>.jsonc
├── hooks/
│   └── <name>                optional: hook script linked to ~/.config/agent-events/hooks/<name>
└── agent-events.json         optional: event → script config linked to ~/.config/agent-events/config.json, merged after the repo default defaults.json
```

- `AGENTS.md` is plain markdown. It is appended after the tool's own rules.
  `${NAME}` inside it is **not** expanded (only host profiles expand).
- `skills/<name>` is linked flat, exactly like a shared skill directory.
- `hosts/<name>.jsonc` is a host profile read by `setup.sh` and
  `render-configs.py` for `--host`/`HOST_PROFILE` selection, by `setup.sh
  list-hosts`, and by the `setup.sh ui` picker. It is never linked into `$HOME`
  and never copied into the repo.
- `hooks/<name>` scripts and the optional `agent-events.json` are installed by
  `setup.sh link` per IF-0005 and the `agent-events` feature
  (`features/agent-events.md`); link never creates them, and `render` ignores
  them.
- No path is required. An empty folder, or no folder, is a no-op. `link`
  creates the folder and its `skills/` only; it never creates `hosts/` or
  `hooks/`.
- The first `setup link` creates the folder and its `skills/` subdirectory when
  they are absent, and writes nothing else: it never creates `AGENTS.md` and
  never edits the contents. `render` and `--dry-run` create nothing. A plain
  file at the overlay path makes `link` exit 1 naming the path.

## What gets installed

| Tool | Prompt | Skills |
| --- | --- | --- |
| opencode | `~/.config/opencode/LOCAL.md` symlink, read through `instructions` in the general config | `~/.config/opencode/skills/<name>` |
| Claude Code | `~/.claude/LOCAL.md` symlink, read through `@~/.claude/LOCAL.md` in `claude/CLAUDE.md` | `~/.claude/skills/<name>` |
| Codex | no file include exists in Codex: `render-configs.py` appends the text of `<overlay>/AGENTS.md` to `developer_instructions` in the rendered `~/.codex/config.toml` | `~/.agents/skills/<name>` |

The two fixed include hooks live in the general sources, so they are present on
every machine whether or not an overlay exists, and a missing file is skipped by
both tools:

- `opencode/opencode.jsonc`: top-level `"instructions": ["~/.config/opencode/LOCAL.md"]`
- `claude/CLAUDE.md`: a final line `@~/.claude/LOCAL.md`

Both tools read the include file and skip it when it cannot be read (missing
path, or a symlink whose target is gone — both fail the read with ENOENT).
That assumption is A-6 in [../scope.md](../scope.md).

Codex has no file include. Its overlay text is baked into the rendered config,
so after editing `AGENTS.md` run `setup.sh render --host <host>` (or
`setup.sh link <tool> --host <host>`) for Codex to pick it up. opencode and
Claude read the symlink at startup. A bare `setup.sh link` links opencode only;
name `claude` and `codex` to get their links too.

## Host profiles in the overlay

`<overlay>/hosts/<name>.jsonc` carries a machine-local host profile without
adding it to the repo. The lookup applies the same way in `setup.sh` and
`render-configs.py`, using the same resolved `<overlay>` folder as the prompt:

| `--host` / `HOST_PROFILE` value | Profile read |
| --- | --- |
| `none` | none (deliberate downgrade) |
| absolute path | that file |
| bare name `<name>` | `<repo>/hosts/<name>.jsonc` if present, else `<overlay>/hosts/<name>.jsonc` |
| value with `/` that is not absolute | error |

- The repo profile wins a same-name overlay copy, and both stay visible and
  selectable: `setup.sh list-hosts` prints every profile with its origin
  (`custom_llm` or `repo`) and the spec that selects it — the bare name for the
  repo copy, the absolute path for the shadowed overlay copy — and the picker
  shows both rows.
- The generated-config marker names the canonical resolved profile file:
  `hosts/<file name>` when directly under the canonical `<repo>/hosts/`, the
  canonical absolute path otherwise. Every `--host` hint the renderer prints
  (`rerun_hint` and the hostless-render downgrade guard) names that canonical
  absolute path, which selects the same file regardless of later overlay or
  repo changes; if the profile was deleted, the hinted run fails naming the
  path.
- `setup.sh sync` audit reads model IDs from the repo profiles and the overlay
  profiles, each loaded by its absolute path.
- The picker accepts `--host`/`HOST_PROFILE`/state values naming a `list-hosts`
  spec or an absolute path to an existing regular file; an absolute path not in
  the host table becomes an ad-hoc host row in the picker.

## Flows

### F-OVL-1 — Add or edit the overlay

1. Create `../custom_llm/AGENTS.md` and/or `../custom_llm/skills/<name>/SKILL.md`.
   If the folder is absent, the first `link` creates it with `skills/`.
2. `bash setup.sh link opencode,claude,codex --host <host> --dry-run` — preview.
3. `bash setup.sh link opencode,claude,codex --host <host>`.
4. Restart the tools. For Codex, the render in step 3 already re-baked the text.

### F-OVL-2 — Remove the overlay

Delete the folder or the file, then run `setup.sh link <tools> --host <host>`
again. Links into the overlay folder are removed. Until that run, a `LOCAL.md`
symlink whose target is gone is unreadable, and both tools skip an unreadable
include the same way as a missing one (A-6). Re-render
(`setup.sh render --host <host>`) to drop the Codex text from
`~/.codex/config.toml`.

### F-OVL-3 — Use another folder

Set `CUSTOM_LLM_DIR=/path/to/folder` for both `setup.sh` and `render-configs.py`,
or pass `--custom-dir /path/to/folder` to `render-configs.py`.

### F-OVL-4 — Use an overlay host profile

1. Create `../custom_llm/hosts/<name>.jsonc` (same schema as
   `hosts/<name>.jsonc`), or point `CUSTOM_LLM_DIR` at the folder holding it.
2. `bash setup.sh list-hosts` — see both origins and the spec that selects each.
3. `bash setup.sh render --host <name>` for a name only the overlay has, or
   `bash setup.sh render --host /abs/path/to/hosts/<name>.jsonc` to select a
   specific file, e.g. the overlay copy of a name the repo also has.
4. The picker does the same on a terminal: `setup` with no arguments, the Host
   row cycles `none`, repo, and `custom_llm` entries, and the review screen
   prints the exact `--host` spec that will run.

## Edge cases

| Case | Behaviour |
| --- | --- |
| Overlay folder absent | `link` creates the empty folder with `skills/` and makes no custom links; `render` leaves `developer_instructions` equal to the general value |
| Plain file at the overlay path | `setup link` exits 1, stderr `Custom overlay is not a directory: <path>`; the file is untouched |
| `AGENTS.md` absent, `skills/` present | skills link; no `LOCAL.md`; codex config unchanged |
| Custom skill name equals a repo shared skill, or for a selected tool one of its own skills | `setup.sh link` exits 1, stderr `Custom skill name collision: <name>`; no custom skill link is written for any tool in that run (all names are scanned before the first custom link) |
| `--group core` | custom skills still link; the group filter applies to repo entries only |
| Custom skill directory removed | its three links are removed on the next `link` |
| `AGENTS.md` absent and a real file or foreign symlink sits at `LOCAL.md` | left untouched; only a symlink pointing into the overlay is removed |
| Foreign file/dir at a custom skill destination, or at `LOCAL.md` when `AGENTS.md` is being linked | moved to `<path>.bak`, link created (same rule as IF-0001a) |
| Foreign symlink at a custom destination being linked | replaced by the link to the overlay, no backup |
| Overlay symlink already at a repo skill name | the collision check runs first, so the run exits 1 and writes nothing; the existing overlay link stays |
| `AGENTS.md` has `"`, `\`, or several lines | renders valid TOML: the combined text is encoded as one TOML string value |
| Second identical `link` | nothing changes, exit 0 |
| `--dry-run` | prints `Would …` lines, writes nothing |
| `${VAR}` inside `AGENTS.md` | left literal |
| `hosts/<host>.jsonc` downgrade guard | unchanged: only the three config targets participate |
| `<overlay>/hosts/` absent | bare-name host lookup finds only `<repo>/hosts/`; `list-hosts` omits `custom_llm` rows; nothing is created |
| `<overlay>` is a plain file | bare-name host lookup finds only `<repo>/hosts/`; `list-hosts` omits `custom_llm` rows and exits 0 (overlay validation stays in `link`, which still exits 1) |
| Same name in overlay and repo | bare name selects the repo copy; `list-hosts` prints the `custom_llm` row with its absolute path, then the `repo` row with the bare-name spec; the picker shows both labels |
| `--host` is an absolute path | that file is read; missing file or directory → `Unknown host` exit 1 / `render-configs` exit 2, naming the path |
| `--host` is a relative path (`hosts/x.jsonc`) | error: `host spec must be a bare name or an absolute path` (setup exit 1, renderer exit 2) |
| Host spec selected by name vs by absolute path for the same file | byte-identical target and marker; `render --check` exits 0 between them |
| Overlay host removed after a render | marker still names the absolute overlay path; a later hostless render hints that path and fails exit 2 |
| `--host` names a directory or other non-regular file | treated as missing: setup exit 1 `Unknown host: ...`, renderer exit 2 `no such host profile` naming the path |
| Profile named `none.jsonc` | `list-hosts` prints its spec as the canonical absolute path (bare `none` is the downgrade spec); picker label carries `(repo)` or `(custom)` |
| Overlay points inside the repo (e.g. `CUSTOM_LLM_DIR=$repo/custom_llm`) | marker label is `hosts/<file name>` only for a file directly under `<repo>/hosts/`; an overlay file elsewhere gets its canonical absolute path |
| Picker seed or state host outside the host-word charset (e.g. `/tmp/a+b.jsonc` or a path with a space) | flag seed exits 1 `Unknown host: <spec>`; state value is ignored softly; never exit 2 from plan validation |

## Acceptance criteria

| ID | Criterion |
| --- | --- |
| REQ-OVL-001 | Overlay directory resolves as rule 1→2→3, normalised to an absolute path; an absent directory is created empty by `link` (not by `render` or `--dry-run`), a plain file at that path exits 1, and `setup.sh` passes its resolved folder to the renderer as `--custom-dir` |
| REQ-OVL-002 | With `AGENTS.md` present, the two `LOCAL.md` symlinks exist and the Codex rendered `developer_instructions` ends with the overlay text after one blank line; with it absent, no link is created and Codex text carries it not at all |
| REQ-OVL-003 | Every `<overlay>/skills/<name>` directory is a flat symlink in all three skill directories, independent of `--group` |
| REQ-OVL-004 | A name colliding with a repo skill exits 1 naming the name, before any custom link is written for any tool in that run |
| REQ-OVL-005 | Stale links into the overlay are removed; when the overlay creates no link, a real file or foreign symlink at the destination is untouched; when it creates one, IF-0001a rules apply |
| REQ-OVL-006 | `--dry-run` writes nothing; a second `link` leaves the tree byte-identical |
| REQ-OVL-007 | Codex overlay text is part of `--check` drift and `--dry-run` diff, is TOML-encoded for any content (quotes, backslashes, newlines), and editing `AGENTS.md` makes `render --check` exit 1 |
| REQ-OVL-008 | `setup all` links the overlay as `link` does, and an overlay present changes no config target; no overlay file is ever written |
| REQ-OVL-009 | A host spec is `none`, an absolute path to a regular profile file, or a bare name resolved repo-first (`<repo>/hosts/<name>.jsonc` then `<overlay>/hosts/<name>.jsonc`); a relative path with `/`, a missing path, or a non-regular candidate fails with the error for that form. Both scripts canonicalise the overlay dir and the profile file identically. The same resolution applies in `setup.sh` (`render`, `link`, `pull`, `all`, `HOST_PROFILE`) and `render-configs.py` (`--host`), using that invocation's resolved overlay folder; an absent or non-directory overlay contributes no overlay hosts and is never an error or created; `pull` messages name the canonical profile path. |
| REQ-OVL-010 | `setup.sh list-hosts` prints `<origin>  <spec>` per regular `*.jsonc` under `<repo>/hosts/` and `<overlay>/hosts/` (non-regular entries skipped): bare name as the spec for the copy bare-name resolution picks, canonical absolute path for a shadowed overlay copy and for a profile whose stem is `none`; ordered by stem in `LC_ALL=C` bytes, `custom_llm` before `repo` on a tie; ignores `--host`, `--group`, `--dry-run`; writes nothing; exit 0. |
| REQ-OVL-011 | The generated-config marker names the canonical resolved profile file: `hosts/<file name>` directly under the canonical `<repo>/hosts/`, else the canonical absolute path. One file selected by bare name or by absolute path yields byte-identical targets and a clean `--check`. Every `--host` hint the renderer prints names the canonical absolute profile path; a hostless render over a host-generated target exits 2, names that profile, and hints `--host <canonical profile path>`; if the file still exists that hint reproduces the target, if it was deleted the run fails naming the path. |
| REQ-OVL-012 | `setup sync` audit collects model IDs from every regular repo host profile and every regular overlay host profile (overlay resolved by the renderer's rule), each loaded by its canonical absolute path so a same-name overlay copy is read as itself; a profile that fails to load fails the audit; an agent file naming an overlay host model ID is a hard finding. |
| REQ-OVL-013 | `setup.sh list-custom-skills` prints one `<name>` per skill directory under `<overlay>/skills/` in `LC_ALL=C` byte order, skipping hidden names and non-directories; absent overlay or `skills/` prints nothing, exit 0; ignores `--host`, `--group`, `--dry-run`; writes nothing. |

## Build checklist

Source files to change (`build`), no other product file:

| File | Change |
| --- | --- |
| `setup.sh` | constants for the overlay env name, default sibling path, `AGENTS.md`, `skills`, `LOCAL.md`; resolve the overlay dir once to an absolute path without `..`; create the folder and its `skills/` on a real `link` when absent; always pass `--custom-dir <resolved>` to `render_one`'s renderer call; in `link_tool`, after a tool's repo entries, run a custom phase: scan overlay skill names against repo skill names for all named tools first (collision → exit 1, no custom links written), then link `LOCAL.md` (opencode, claude) and the skill entries (all three) by their own rule, not through `link_one` (whose missing-source check would exit 2); a symlink under the overlay is "ours" for in-place replacement in the repo pass, is never group-filtered, and is removed only when its source is gone; bash 3.2 only (MOD-0003) |
| `scripts/render-configs.py` | `--custom-dir DIR`; resolution CLI > `CUSTOM_LLM_DIR` > `<repo>/../custom_llm`, normalised; in `compose_codex`, rewrite the `developer_instructions` assignment through the TOML string encoder with general text + `"\n\n"` + trimmed overlay `AGENTS.md` when the file exists and is non-empty (one assignment, no raw append); no `${NAME}` expansion; no change to other tools, markers, modes, or `--verify` |
| `opencode/opencode.jsonc` | add `"instructions": ["~/.config/opencode/LOCAL.md"]` |
| `claude/CLAUDE.md` | add final line `@~/.claude/LOCAL.md` |
| `tests/harness.py` | add `custom_llm` to `SNAPSHOT_ROOTS` |
| `tests/test_overlay.py` | new module, block L cases T-0200…T-0217 |
| `README.md`, `CLAUDE.md` | document the overlay folder, `CUSTOM_LLM_DIR`, and the Codex re-render note |

## Host profiles — build checklist (REQ-OVL-009…012, REQ-UI-021…023)

| File | Change |
| --- | --- |
| `setup.sh` | one host-spec resolver (sets `HOST_PROFILE_PATH`, the canonical absolute profile path, or empty) used by `resolve_host`, `cmd_pull`, and `cmd_list_hosts`: `none`/empty → none; starts with `/` → canonicalise the file, require `-f`; contains `/` otherwise → exit 1 `host spec must be a bare name or an absolute path`; bare name → canonical `<repo>/hosts/<name>.jsonc` if `-f`, else canonical `<overlay>/hosts/<name>.jsonc` if `-f`; missing/non-regular → `Unknown host: <spec> (no host profile at <candidates>)`. Overlay dir is the already-resolved `CUSTOM_DIR`; canonicalise it when it exists (resolve already does `cd`+`pwd -P`). `HOST` keeps the raw spec for `host_render_args`; `cmd_pull` uses `HOST_PROFILE_PATH` in its messages. Add `list-hosts` (`cmd_list_hosts`) per REQ-OVL-010: collect `*.jsonc` regular files from both dirs into arrays, selection-sort by stem with `[[ < ]]` under `LC_ALL=C` (no external `sort`/`ls`; A-5 closed PATH), tie `custom_llm` before `repo`; spec = bare stem except shadowed overlay rows and stem `none` → canonical absolute path; print `<origin>  <spec>`. Add the command to grammar, help, and the `--host`/`--group` ignore list; document the absolute-path `--host` form in `help`. bash 3.2 only |
| `scripts/render-configs.py` | `--host` accepts the same host spec; one resolver `resolve_host(repo, spec, custom_dir)` canonicalises (`Path.resolve()` when it exists, else `abspath`+`expanduser`) the overlay dir, repo, and profile file; requires `is_file()` on every candidate; tries `<repo>/hosts/<name>.jsonc` then `<overlay>/hosts/<name>.jsonc`; errors with the contract texts. `resolve_custom_dir` must return the canonical path when the dir exists, matching `setup.sh`. `load_host` returns the profile plus its canonical path; the overlay folder is computed once and used for both the Codex prompt and host lookup. Marker label: canonical path directly under canonical `<repo>/hosts/` → `hosts/<file name>`, else canonical absolute path; parse the label back from the marker text between ` from ` and ` — do not edit` (replace the `HOST_MARKER` regex), giving `installed_profile`. `refuse_downgrade` and `rerun_hint` take `repo`, convert a repo-relative label with `repo`, and always print `--host <canonical absolute profile path>`; the same file by any spec renders identical text |
| `scripts/sync-agents.py` | `host_model_tokens` loads each regular repo `hosts/*.jsonc` by its canonical absolute path (not `load_host(REPO_ROOT, stem)`, which could load the wrong candidate) and, when `<overlay>/hosts/` exists (overlay via the renderer's `resolve_custom_dir(REPO_ROOT, None)`), each regular overlay `*.jsonc` by canonical absolute path; no new flag; errors unchanged |
| `setup.sh` (list-custom-skills, REQ-OVL-013) | add the command (`cmd_list_custom_skills`) next to `list-hosts`: every directory under `<overlay>/skills/`, hidden names skipped, insertion-sorted in `LC_ALL=C` (no external `sort`); add to grammar, help, and the ignore list |
| `scripts/setup-ui.sh` (custom skills, REQ-UI-024) | `ui_discover_custom_skills` calls `bash "$SETUP_SH" list-custom-skills`; failure exits 2; Screen 1 adds a read-only `custom (custom_llm)` row after the last group row when the list is non-empty |
| `scripts/setup-ui.sh` | `ui_discover_hosts` calls `bash "$SETUP_SH" list-hosts`; parse rows per MOD-0004 (split at first two-space run), host entries carry label/origin/spec, `none` prepended and ad-hoc abs seed appended; Host row shows the label; plan host word carries the spec validated by the host-word charset; seeds and state accept `none`, discovered specs, and existing regular absolute paths matching the charset; state writes the spec |
| `tests/test_overlay.py` | block N cases T-0231…T-0237, T-0245…T-0249 |
| `tests/test_ui.py` | block O cases T-0250…T-0252 |
| `tests/test_ui.py` | UI cases T-0238…T-0244 |
| `README.md`, `CLAUDE.md` | document `<overlay>/hosts/`, `--host` absolute path, `list-hosts`, and the picker's overlay host labels |

Not changed by this feature: `${NAME}` expansion, target paths and modes, the
host-profile schema, overlay prompt/skill behaviour, `link` (it does not create
`hosts/`), and `.ui-state` keys.
