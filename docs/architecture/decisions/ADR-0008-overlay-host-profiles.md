# ADR-0008 — Host profiles in the custom overlay, selected by bare name or absolute path

**Status:** accepted; pending build

## Context

The user keeps machine-local host settings out of this repo, in the same
standalone overlay folder (`../custom_llm`, ADR-0007) that already holds
`AGENTS.md` and `skills/`. The host profiles in `hosts/` are committed working
examples, so a private profile — a token-bearing endpoint, a home-only model
list — should live in `<overlay>/hosts/<name>.jsonc`. The setup picker
(`setup.sh ui`) did not offer them: its host table was a `hosts/*.jsonc` glob
inside the repo.

The user asked to include `<overlay>/hosts/` in the picker when it exists and
to see both copies when a name exists in both places. They rejected a
qualified selector such as `--host custom/<name>` and asked that `--host` also
accept an absolute path to a profile file, which selects one file explicitly.

## Decision

1. **One host spec, two forms.** `--host`/`HOST_PROFILE` takes `none`, an
   absolute path to a `.jsonc` profile, or a bare name. A bare name resolves
   `<repo>/hosts/<name>.jsonc` first, then `<overlay>/hosts/<name>.jsonc`; an
   absolute path reads that file. The rule lives in one place per process —
   `setup.sh resolve_host` and `render-configs.py` — and both use the resolved
   overlay folder they already share via `--custom-dir` (IF-0005).
2. **Repo wins a same-name overlay copy; both stay visible.** A new
   `setup.sh list-hosts` prints `<origin>  <spec>` for every profile: the bare
   name for the copy bare-name resolution picks, the canonical absolute path
   for a shadowed overlay copy. The picker calls it instead of globbing `hosts/`,
   so it does not re-implement overlay resolution (MOD-0004), and labels each
   host row with its origin.
3. **The marker names the canonical resolved file.** A generated config's
   marker records `hosts/<file name>` only when the canonical profile path is
   directly under the canonical `<repo>/hosts/`, else the canonical absolute
   path; the label is parsed back by the known marker format, not a path
   regex. The same file selected by name, symlinked path, or absolute path
   renders identical text. Every renderer `--host` hint prints the canonical
   absolute profile path, which keeps selecting the same file even if the
   overlay changes.
4. **The sync audit sees overlay profiles too.** `sync-agents.py` loads every
   repo and overlay host profile by absolute path when collecting model IDs,
   so a same-name overlay copy is still read as itself.

## Alternatives rejected

| Alternative | Why rejected |
| --- | --- |
| Qualified selector `--host custom/<name>` | User rejected it: a second name syntax to learn and quote, and path characters spread into the plan-word charset for all words. An absolute path already names one file. |
| Overlay copy wins a same-name repo profile | The user asked for the repo profile to be the default when a name exists in both: the committed example stays the predictable choice, and a machine-local override is selected by its absolute path. |
| Silent shadow; hidden row | The user wanted to see both and pick either; a shadowed overlay copy has no way to be selected without an explicit path spec. |
| Overlay host profiles merged into `hosts/<name>.jsonc` | That is the repo; the folder would stop being standalone and portable across machines. |
| Separate `--custom-host` or `--host-source` flag | Duplicates the host selection surface on every command (`render`, `link`, `pull`, `all`, `ui`, `HOST_PROFILE`). |
| Picker resolves the overlay folder itself | Duplicates the overlay rule that MOD-0004 forbids the UI from owning; `list-hosts` keeps one source. |

## Consequences

- The `--host` value is no longer always a bare name: the generated marker and
  the downgrade guard can contain an absolute path, and the picker's plan may
  carry one (`--host /abs/.../hosts/x.jsonc`).
- `list-hosts` output is the picker's only host source; `setup.sh help`, the CLI
  contract (IF-0001 "Host spec"), and `docs/ui/screens.md` name the labels.
- `setup.sh link` still creates only `skills/` in an absent overlay; `hosts/` is
  never created by any command.
- `--host` with a relative path containing `/` is now an explicit error, not a
  failed `hosts/<spec>.jsonc` join.
- `.ui-state` `host` may be an absolute path; an absolute path not in the host
  table becomes an ad-hoc `path` entry in the picker. Seed and state host
  values are accepted only when they are representable as a plan word
  (`none`, bare name, or path in `[A-Za-z0-9._/-]`), so fail-soft state reading
  never reaches an exit-2 plan error.
- `render-configs.py` canonicalises the overlay folder when it exists, matching
  `setup.sh`; a symlinked overlay or repo path yields identical markers.
