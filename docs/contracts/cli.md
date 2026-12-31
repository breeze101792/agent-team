# CLI contract — the three scripts under test

The external boundary this suite asserts. Every row is derived from the source
cited beside it; a change to the source that changes a row must change this
file and the mapped test together (`testing/trace.md`).

## IF-0001 — `setup.sh`

Entry: `bash setup.sh [options] <command> [args]` (`setup.sh:126-249`).

### Grammar

| Input | Result |
| --- | --- |
| no command | with no arguments at all and both stdin and stdout a terminal, runs `ui`; otherwise runs `all` (`setup.sh:1416-1426`) |
| `pull`, `render`, `link`, `list-groups`, `list-hosts`, `list-custom-skills`, `sync`, `all`, `ui`, `help` | selects the command |
| first non-flag, non-command word after `link`/`all` | tool list, comma-separated (`setup.sh:1401-1409`) |
| `--host N`, `--host=N` | host spec (see "Host spec"); second occurrence is an error |
| `--host` with no value, `--group` with no value | error, exit 1 (`setup.sh:1359`, `:1168`) |
| `--group N`, `--group=N` | group list; second occurrence is an error |
| `--dry-run` | read-only preview for `pull`, `render`, `link`, `all`; for `sync` see IF-0003 |
| `--check` on any command other than `render` | error, exit 1 (`setup.sh:1430-1432`) |
| `--host` or `--group` on `list-hosts` | ignored, like `list-groups` |
| `--print-plan` | only with `ui`; prints the composed plan; needs no TTY; on any other command, error, exit 1 (`setup.sh:1436-1439`) |
| `--check` together with `--dry-run` on `render` | `--check` wins: reports drift and exits 1, writes nothing (`setup.sh:423-425`) |
| `-h`, `--help`, `help` | prints usage, exit 0 |
| any unknown word | error, exit 1 (`setup.sh:1398`, `:1196`) |
| anything after `sync` | passed to `sync-agents.py`, with two rewrites (`setup.sh:1482-1508`) |

`sync` argument rewrites (`setup.sh:1482-1508`):

| Form | Rewritten to |
| --- | --- |
| `setup sync` (no arguments) | `check --all` |
| `setup sync --dry-run apply …` / `setup sync --dry-run rules apply …` | `apply … --dry-run` / `rules apply … --dry-run` |
| `setup --dry-run sync apply …` / `setup --dry-run sync rules apply …` (no `--dry-run` already) | `apply --dry-run …` / `rules apply --dry-run …` |

### Host spec

A host selection value (`--host`, `HOST_PROFILE`) is one of the forms below.
The same forms and resolution order apply in `setup.sh` and
`scripts/render-configs.py` (`--host`), so one spec selects the same file in
both. `<overlay>` is the resolved overlay folder (IF-0005); `<repo>` is the
canonical directory holding `setup.sh` (or `--repo` for the renderer). A
profile must be a regular file (`-f` / `Path.is_file()`); a missing path, a
directory, or any other non-regular file fails as a missing spec.

Canonicalisation is identical in both scripts: `<overlay>` is the canonical
path of the folder when it exists (symlinks and `..` resolved), else its
normalised absolute path; the selected profile file is canonicalised before it
is read, compared, labelled, or named in a message.

| Spec form | Resolves to |
| --- | --- |
| `none` | no host profile (deliberate downgrade) |
| absolute path (starts with `/`) | that file (any name; `.jsonc` not required), canonicalised |
| value with `/` that is not absolute | error: a host spec must be a bare name or an absolute path |
| bare name (non-empty, no `/`) | `<repo>/hosts/<name>.jsonc` when it is a regular file, else `<overlay>/hosts/<name>.jsonc` when it is a regular file — the repo copy wins a same-name overlay copy |
| empty | no host profile (existing behaviour, unchanged) |

- A missing spec exits 1 from `setup.sh` (message begins `Unknown host: <spec> (` and names every candidate path tried) and 2 from `render-configs.py` (`host: <paths>: no such host profile`, candidates joined with ` or `).
- A relative-path spec exits 1 / 2 with a message containing `host spec must be a bare name or an absolute path`.
- An absent or non-directory `<overlay>` contributes no overlay hosts; it is never an error and never created by a lookup.
- The name lookup scans only `*.jsonc` regular files for the list (`list-hosts`), but resolution by bare name checks the same `<overlay>/hosts/<name>.jsonc` path directly, so a non-`.jsonc` file in an overlay hosts dir is ignored by the list and never reached by a bare name.

### Host and group selection

| Rule | Source |
| --- | --- |
| host = `--host`, else `HOST_PROFILE`, else none; `--host none` means deliberate no-host | `setup.sh:1170-1194` |
| host spec resolution follows the "Host spec" table; missing → exit 1, relative path → exit 1 | `setup.sh` `resolve_host` |
| host selection applies to `render`, `link`, `pull`, `all` only; `list-groups`, `list-hosts`, `sync`, `help` ignore it; `ui` receives the raw spec as a seed and validates it itself (MOD-0004) | `setup.sh:1443-1446` |
| group = `--group`, else `SKILL_GROUP`, else `all`; `ui` receives `--group`/`SKILL_GROUP` as a seed and validates it itself (MOD-0004) | `setup.sh:1145-1162`, `:1231-1233` |
| `ui` seed order: flag, then `HOST_PROFILE`/`SKILL_GROUP`, then `<repo>/.ui-state`, then the default; only the flag and environment specs exit 1 when bad | MOD-0004 |
| `all` combined with another group, an empty name, or an unknown name → exit 1 | `setup.sh:1103-1134` |

### Commands and effects

| Command | Exit 0 | Exit 1 | Exit 2 | File-system effect | Source |
| --- | --- | --- | --- | --- | --- |
| `pull` | models pulled (or `--dry-run` listed); no host → "nothing to pull" | `ollama` not on `PATH`; host profile unreadable ("Cannot read the pull entries"); `scripts/render-configs.py` missing or `python3` missing | — | none (calls `ollama pull` per model) | `setup.sh:375-412`, `:285-294` |
| `pull`, `ollama pull` fails | — | — | — | **exit status is `ollama`'s own** (`set -e`, `setup.sh:2`); later models and later commands do not run | `setup.sh:407` |
| `render` | targets installed, unchanged, or reported (`--dry-run`) | `--check` found drift | compose, validate, verify, downgrade-guard, or IO failure | installs `~/.config/opencode/opencode.jsonc`, `~/.claude/settings.json`, `~/.codex/config.toml`; foreign target renamed `.bak[.N]`; `--dry-run` and `--check` write nothing; renders one tool per process in order opencode → claude → codex, so a failure leaves earlier tools installed and later tools untouched, and a failing tool writes no target of its own | `setup.sh:417-437`, `render-configs.py:1136-1176` |
| `render` with renderer missing | — | "Render helper not found" | — | none | `setup.sh:321-330` |
| `link [tools]` | entries linked and each tool's config rendered | unknown tool; failed non-fatal entry | renderer error → stops that tool before its remaining entries; a missing `file` source or missing `entries`/`tree` source → "Source not found", entries already linked for that tool stay | per-entry symlinks in a real destination dir; foreign entry → `.bak`; our stale links removed; see IF-0001a | `setup.sh:1218-1247`, `:476-611`, `:614-721` |
| `list-groups` | prints one line per group then `all`: `name  count  members` | — | — | none | `setup.sh:1204-1216` |
| `list-hosts` | prints one line per selectable host profile: `<origin>  <spec>` | — | — | none | `setup.sh` `cmd_list_hosts` |
| `list-custom-skills` | prints one line per overlay skill directory: `<name>` | — | — | none | `setup.sh` `cmd_list_custom_skills` |
| `sync …` | see IF-0003 | drift or audit failure; setup-level usage error | helper usage/format error | mirror files on `apply` only | `setup.sh:1260-1290` |
| `sync` with helper missing | — | "Sync helper not found" | — | none | `setup.sh:1262-1265` |
| `ui` | quit from a menu; `--print-plan` printed the plan | bad seed (`--host`/`--group` spec), not a TTY, or `TERM=dumb` | discovery failure (`list-groups`, `list-hosts`, or `list-custom-skills` failed; a malformed `list-hosts` row), invalid argv word | `<repo>/.ui-state` written after an exit-0, non-dry `setup`/`render`/`pull`/`full` run that the UI launched (IF-0006); a run inside the UI otherwise has the effect of the command it composes, run in the foreground; a run's result never changes the UI exit code | MOD-0004, `docs/ui/screens.md` |
| `ui --print-plan` | prints one `bash <repo>/setup.sh …` line per selectable mode, in mode order, then exits | bad `--host`/`--group` seed | discovery failure | none; reads `<repo>/.ui-state` as a seed | MOD-0004, `docs/ui/screens.md` |
| `ui` with `--host`, `--group`, `--dry-run` | forwarded raw to the UI as seeds for the initial selection; `setup.sh` does not resolve them for `ui` | — | — | none | MOD-0004 |
| `all` | `pull` then `link` for the default tool (`opencode`) | first failure | renderer error | as `pull` + `link` | `setup.sh:1249-1254` |
| `help` | prints usage | — | — | none | `setup.sh:126-248` |

### `list-custom-skills` output

| Rule |
| --- |
| one line per directory directly under `<overlay>/skills/`; hidden names skipped; regular files and other non-directories skipped |
| line is the directory name (the skill name), no origin field |
| order: `LC_ALL=C` byte order; implemented in bash only (no external `sort`/`ls`; A-5 closed PATH) |
| absent or non-directory `<overlay>`, or absent `<overlay>/skills/`: no output, not an error, nothing created |
| ignores `--host`, `--group`, `--dry-run`; exit 0 |

### `list-hosts` output

| Rule |
| --- |
| one line per regular `*.jsonc` file in `<repo>/hosts/` and in `<overlay>/hosts/` when the overlay hosts directory exists; a directory or other non-regular entry named `*.jsonc` is skipped |
| line format: `<origin>  <spec>` — origin first, then the first run of two spaces, then the spec to end of line; a spec may contain single spaces; `<origin>` is `repo` or `custom_llm`; `<spec>` is a value the "Host spec" table resolves back to that file |
| `<spec>` is the bare `<name>` for the entry bare-name resolution picks (every `repo` entry, and a `custom_llm` entry with no same-name `repo` entry); a shadowed `custom_llm` entry's spec is the canonical absolute path of its file; a profile whose stem is `none` always gets its canonical absolute path, because bare `none` is the downgrade spec and never resolves to a profile |
| order: by profile name (file stem) in `LC_ALL=C` byte order; for an equal name, `custom_llm` before `repo`; implemented in bash only (no external `sort`/`ls`; A-5 closed PATH) |
| absent or non-directory `<overlay>` contributes no rows and is not an error; no file or directory is created |
| ignores `--host`, `--group`, `--dry-run`; exit 0 |

### IF-0001a — link effects

| Rule | Source |
| --- | --- |
| the tool's render runs before its other entries | `setup.sh:258-283` |
| destination becomes a real directory; each entry is one symlink to the repo | `setup.sh:513-568` |
| a symlink already pointing at the same source is left alone | `setup.sh:567-570`, `:661-666` |
| a symlink elsewhere is replaced, no backup | `setup.sh:716-721` |
| a foreign file/dir at a `file`/`dir` destination is moved to `<path>.bak` | `setup.sh:723-729` |
| a foreign entry inside a linked directory is moved to `<entry>.bak` | `setup.sh:594-600` |
| a foreign file at an `entries`/`tree` destination path is moved to `<dst>.bak` and replaced by a real directory | `setup.sh:540-547` |
| a whole-directory symlink at an `entries`/`tree` destination is replaced by a real dir with per-entry links | `setup.sh:527-534` |
| a missing `dir` source is created inside the repo, then linked | `setup.sh:697-702` |
| a missing `file` source or `entries`/`tree` source → exit 2 | `setup.sh:679-689`, `:651-654` |
| shared skills link flat from `skills/<group>/<skill>`; a tool's own `skills/` entries link too | `setup.sh:488-511`, `:79-110` |
| under `--group`, every linked entry is filtered by its group name; an entry in no group (the opencode plugin `agent-identity`) is **not linked**, and a previously linked one is removed | `setup.sh:562-565`, `:583-586` |
| codex checks name collisions and group coverage before linking | `setup.sh:755-759` |
| links into the repo that are no longer selected, or whose target was deleted upstream, are removed; foreign links and real files untouched | `setup.sh:619-663` |
| after a tool's repo entries, the custom overlay links are handled per IF-0005: `LOCAL.md` (opencode, claude), skill links (all three); not filtered by `--group` | IF-0005 |

## IF-0002 — `scripts/render-configs.py`

Entry: `render-configs.py [--host SPEC] [--repo DIR] [mode] [TOOL...]`
(`scripts/render-configs.py:1103-1176`). `--host SPEC` takes a host spec per
the IF-0001 "Host spec" table, resolved with the overlay folder this invocation
uses (`--custom-dir`, else `CUSTOM_LLM_DIR`, else `<repo>/../custom_llm`), so
`--host <spec>` and `setup.sh --host <spec>` select the same file.

| Mode | Writes | Exit |
| --- | --- | --- |
| default | installs, skipping unchanged targets; foreign target is overwritten without a backup unless `--backup-if-foreign` | 0; 2 on any `ConfigError` |
| `--check` | nothing | 0 clean, 1 drifted, 2 error |
| `--dry-run` | nothing | 0 (even when drifted) |
| `--verify` alone | nothing | 0; 2 on `ConfigError` |
| `--verify --backup-if-foreign` | verifies first, then installs | 0; 2 if verify fails |
| `--verify` with a tool list that is not opencode | nothing | 2 (`cmd_verify` needs the opencode target) |
| `--pull` | nothing; prints `pull` entries one per line | 0; 2 |
| `--print-target TOOL` | nothing; prints the expanded target path | 0; 2 |
| `--print-marker TOOL` | nothing; prints the generated marker | 0; 2 |
| `--repo DIR` | resolves the repo root from `DIR` instead of the script's parent | — |
| `--custom-dir DIR` | uses `DIR` as the overlay folder for the Codex append and for bare-name host lookup (IF-0005); overrides `CUSTOM_LLM_DIR`; `setup.sh` always passes its resolved folder | — |

| Rule | Source |
| --- | --- |
| all tools named in one invocation are composed and validated before the first write | `render-configs.py:738-746`, `:959-992` |
| target modes: opencode 0600, claude 0600, codex 0600 (a host profile may carry a credential in a codex table) | `:108`, IF-0002b |
| generation marker: first-line comment for opencode/codex, `_generated` key for claude | `:331-346` |
| the marker names the resolved profile file, not the spec string: its canonical path directly under the canonical `<repo>/hosts/` → `hosts/<file name>`; otherwise the canonical absolute path. The label sits between ` from ` and ` — do not edit` on the marker line (or in `_generated`) and is read back by that format, not by a `hosts/` regex, so labels with spaces or other characters parse. The same file selected by bare name, symlinked path, or absolute path produces byte-identical target text and a clean `--check` | IF-0002 |
| a generated target gets no backup; a foreign regular target is renamed to the first free `.bak` / `.bak.1` / `.bak.2`… | `:875-907` |
| a symlink target is replaced by a regular file via `os.replace`; its referent is not written | `:208-221`, `:885-890` |
| hostless render over a host-generated target → exit 2, no write; `--host none` allowed; the message names the profile path the target was rendered from and prints `re-run with --host <canonical absolute profile path> to keep it, or with --host none to downgrade deliberately` (a repo-relative marker label is resolved against `repo` for this hint) | `:366-376`, `:1058` |
| every `--host` hint the renderer prints (`rerun_hint` after `--check`/`--dry-run`, and the downgrade guard) names the canonical absolute profile path, whether the host came from `--host`, from the marker, or from no host at all, so a later overlay or repo change cannot make the hint select a different file | IF-0002 |
| `${NAME}` expanded from the environment; unset or empty → exit 2 naming profile, key path, variable | `:469-507` |
| host-profile top-level key outside `pull`/`opencode`/`claude`/`codex`, or a tool section that is not an object → exit 2 naming the key | `:395-466`, IF-0002b |
| host-profile override rules (any tool key accepted, merge, type clash, `null`, non-finite number, codex patch and expected-document check) → IF-0002b | IF-0002b |
| opencode verify: exit non-zero, config path absent from stdout (`:786-787`), or `kind=invalid` diagnostic naming the path → exit 2; `kind=unsupported` passes | `:778-798`, `:848-873` |
| `opencode` absent from `PATH` → warning on stderr, install continues | `:849-853` |
| diff output masks credential values — any double- or single-quoted string literal matching `sk-`, `Bearer `, `ghp_`, `xox` anywhere on the line, and every literal in the value of a credential-named key (`SECRET_KEY`, also matching a key ending in `_key`/`_pat` or containing `cookie`/`dsn`), including an array value and its continuation lines; installed files keep them | `:714-738`, IF-0002b |
| Codex `developer_instructions`: merged value (host if set, else general), one blank line, then `<overlay>/AGENTS.md` trimmed, when that file exists and is non-empty; no expansion of `${NAME}`; part of `--check` and `--dry-run` | IF-0005, IF-0002b |
| existing profiles under `hosts/` and `tests/profiles/` render byte-identical to the previous renderer, including the no-host note for a profile with no `codex` section | IF-0002b |

## IF-0002b — host-profile overrides

A host profile may name any setting of any tool and wins over the general
source. Spec: `requirements/features/host-profile-overrides.md`.

| Rule | Source |
| --- | --- |
| top level is `pull`, `opencode`, `claude`, `codex`; each tool section is an object; `pull` is a list of strings | IF-0002 |
| every other key in `opencode`, `claude`, `codex` is that tool's own config key, verbatim, at any depth | IF-0002 |
| remaining shape checks: `opencode.model` string, `opencode.provider` object, `opencode.policies` list of objects, `claude.env` string-to-string map — each only when present | IF-0002 |
| merge, all three tools: objects recurse; scalars and arrays replace wholesale; no delete syntax; an object/non-object clash exits 2 naming the key path and the general source file | IF-0002 |
| `null`, `NaN`, `Infinity` in any section → exit 2 naming the key path | IF-0002 |
| opencode and claude sections are deep-merged as whole sections (key whitelist removed) | IF-0002 |
| codex section: the general TOML is parsed, deep-merged with the section, and the general text is patched — an existing assignment rewritten in place with its key text, comments above it, and any trailing inline comment kept; a new key inserted after its existing table's last assignment line; a new table emitted at the marker in host-section order (table scalars before child headers, a table with only child tables gets no header of its own, a scalar under an implicit header-prefix parent gets a `[parent]` block at the marker, `model_providers` is an ordinary table and stays last for the checked-in profiles) | IF-0002 |
| codex value types: string, 64-bit signed integer, boolean, finite float, array of scalars, table; array of objects, nested array, `null`, non-finite float, out-of-range integer → exit 2 naming the full key path; a lone-surrogate string in any section → exit 2 naming the key path | IF-0002 |
| codex a key that a parsed document has but the text cannot locate (inline table, array-of-tables header, a namespace created by a dotted key with a new child) → exit 2 naming the key path and `keep this key as its own single-line assignment or a [table] header in codex/config.toml` | IF-0002 |
| composed codex text is parsed and must equal the deep-merged expected document exactly (including `developer_instructions`); mismatch or parse error → exit 2 naming the first differing key path; no target is written | IF-0002 |
| codex key-path matching is by parsed key path, so `[projects."/home/shaowu"]` is matched by value, not by text; the original key text is kept when its value is rewritten | IF-0002 |
| marker placement check runs whenever the emitted block contains any `[table]` header | IF-0002 |
| codex marker: with a non-empty host `codex` section the marker is replaced by the emitted block and dropped when that block is empty; with no host profile or a profile with no `codex` section the marker becomes `CODEX_NO_HOST_NOTE` | IF-0002 |
| mode repair: a target whose text is unchanged but whose mode differs from its target mode is chmod-ed on the next install | IF-0002 |
| `${NAME}` expansion covers every string of every section, including new keys; unset or empty → exit 2 naming profile, key path, variable | IF-0002 |
| error key paths print as `<tool>.` plus dot-joined segments, a segment JSON-quoted unless it matches `[A-Za-z0-9_-]+`, and a list entry as `[index]` | IF-0002 |

## IF-0003 — `scripts/sync-agents.py`

Entry: `sync-agents.py <check|apply|audit|list|rules> [--tool claude|codex|both] …`
(and `rules apply [--all | agent …] [--tool …] [--dry-run]`).
(`scripts/sync-agents.py:956-1008`). A missing or unknown subcommand — including
a bare `sync-agents.py` — is an argparse usage error, exit 2.

| Action | Exit 0 | Exit 1 | Exit 2 | Writes | Source |
| --- | --- | --- | --- | --- | --- |
| `check [--all] [agent…]` | no drift, no audit failure | any drift or hard audit finding | unknown agent, bad tool name, unreadable source, unloadable host profile, malformed or missing `RULE.md` | nothing | `:768-800` |
| `apply …` (no `--dry-run`) | applied and post-apply audit clean | post-apply audit failed | no agent named, unknown agent, bad tool, malformed or missing `RULE.md` | named mirrors; `check`-style audit report on every named agent | `:803-846` |
| `apply … --dry-run` | diff printed; **no audit runs** | — | no agent named, unknown agent, bad tool (does not read `RULE.md`) | nothing | `:823-836` |
| `audit` | clean | any hard finding | no agents, no host profiles, profile error, malformed or missing `RULE.md` | nothing | `:848-859` |
| `list` | always | — | — | nothing | `:929-946` |
| `rules apply …` (no `--dry-run`) | applied and post-apply audit clean | post-apply audit failed | no agent or `--all`, or both; unknown agent; malformed or missing `RULE.md`; a chosen agent named in no block; a composition or format failure; IO error | named source bodies and their existing mirrors; audit report on every named agent | `:849-912` |
| `rules apply … --dry-run` | diff printed; **no audit runs** | — | no agent or `--all`, or both; unknown agent; malformed or missing `RULE.md`; a chosen agent named in no block; a composition or format failure | nothing | `:849-912` |

| Rule | Source |
| --- | --- |
| `--tool` must follow the action word | `:956-993` |
| hard findings: foreign frontmatter key (`MIRROR_KEYS`), a `model` key, a host-profile model ID as a whole token | `:87-105`, `:604-642` |
| advisory findings (missing optional key, another tool's mechanism named) do not change the exit code; `audit` prints status `warn` (`:666`), `check` prints `review` (`:783`) | `:604-642`, `:662-668` |
| an agent with no mirror file is reported `missing` by `list` and `no mirror` by `check`; the opencode-only primaries `build`, `design`, `plan` have no mirror | `:784-787`, `:929-946` |
| the audit reads its model IDs through the renderer's host loader: every regular `repo/hosts/*.jsonc` file and, when `<overlay>/hosts/` exists, every regular overlay `*.jsonc` profile (overlay canonicalised by the renderer's rule, `CUSTOM_LLM_DIR` honoured, no new flag); each profile is loaded by its canonical absolute path so a same-name overlay copy is still read as itself; a profile that fails to load fails the audit, and no model ID in any loaded profile fails it | `:566-600`, IF-0005 |
| frontmatter keys other than `description` are preserved by `apply` | `:322-345`, `:430-452` |
| `rules apply` takes the same agent selection as `apply`: `--all` or one or more agent names; both or neither is exit 2; `--tool` selects the mirrors only, sources are always written | `:861-924` |
| `rules apply` composes every new source and mirror text and validates it (including the codex TOML round-trip) before the first write; a composition or format failure exits 2 with every file untouched | `:861-924` |
| `rules apply` strips every `## Shared rules` section from the source body, appends the section from `RULE.md` (IF-0003a), writes a file only when its text changed, then writes mirrors by the `apply` path, drift warning included | `:861-924` |
| the audit's shared-rule check runs on every audited file — source and mirrors | `:640-642` |

### IF-0003a — `RULE.md` and the `## Shared rules` section

`RULE.md` at the repo root is the source of truth; design:
`docs/requirements/features/agent-rules.md`.

| Rule |
| --- |
| file format: optional text before the first `## ` heading, then one block per `## <name>` heading; the first non-blank line after it is `Agents: <name>[, <name>]*` with names matching `[a-z0-9][a-z0-9-]*`; the block text is every line after that line up to the next `## ` heading or EOF |
| block text must be non-empty; comparison trims trailing spaces per line and leading/trailing blank lines |
| parse failures exit 2 naming `RULE.md:<line>` and the reason, writing nothing, and are the same on every command that reads the file: missing file, block heading with no `Agents:` line, empty block text, invalid name, a name twice in one block, a block with one agent, a name with no `opencode/agents/<name>.md`; a source agent named in no block is instead an audit hard finding (`shared rule: missing section`) and exit 2 from `rules apply` when that agent is chosen |
| a block is a set of agents, independent of the `Teams.md` pools; an agent may be named by several blocks |
| an agent's section is the heading `## Shared rules`, one blank line, then the text of each block naming it in `RULE.md` order separated by one blank line, as the body's last part, to end of file; the heading appears once; the rest of the body, the frontmatter, and `description` are unchanged |
| audit hard findings on every audited file (source and mirrors): `shared rule: missing section` when the heading is absent (or no block names the agent), `shared rule: section differs from RULE.md (blocks: <names>)` when it is present with other text, appears more than once, or is not last; heading comparison ignores trailing spaces; `audit`, `check`, and a post-apply audit all exit 1 on either |
| `rules apply` removes every `## Shared rules` section (heading to the next `## ` heading or EOF) and appends the composed section; that heading is tool-owned |
| `--dry-run` prints a unified diff per file that would change, writes nothing, and runs no audit |
| `RULE.md` is read-only to every command; nothing writes it |

## IF-0005 — custom overlay (`CUSTOM_LLM_DIR`, default `<repo>/../custom_llm`)

Standalone folder read by `setup.sh link` and `render-configs.py`. It can be
absent; nothing is ever written into it. Design:
`docs/requirements/features/custom-llm.md`.

### Resolution

| Rule | Applies to |
| --- | --- |
| `--custom-dir DIR` wins when given | `render-configs.py` only |
| else `CUSTOM_LLM_DIR` when set and non-empty | both |
| else `<repo>/../custom_llm` (`<repo>` = directory holding `setup.sh`, or `--repo` for the renderer) | both |
| the result is normalised to an absolute path with `..` collapsed before it is read or linked; a relative value is taken against the command's working directory; when the folder exists, both scripts canonicalise it (symlinks resolved; `setup.sh` `cd` + `pwd -P`, renderer `Path.resolve()`), so a symlinked overlay yields the same path in both | both |
| `setup.sh` resolves the folder once and passes it to every renderer call as `--custom-dir`, so both processes use the same folder | `setup.sh` |
| the same resolved folder is where a bare host name falls back to `<overlay>/hosts/<name>.jsonc` when the repo has no `hosts/<name>.jsonc` (IF-0001 "Host spec") | both |
| absent directory: `setup.sh link` creates it with a `skills/` subdirectory, writes nothing else, creates no overlay links, removes stale ones, and leaves the Codex text unchanged; `render` and `--dry-run` create nothing; a plain file at that path exits 1 | `setup.sh` |

### Overlay layout

| Path | Kind | Meaning |
| --- | --- | --- |
| `<overlay>/AGENTS.md` | optional file | markdown added to the system prompt; `${NAME}` is literal, not expanded |
| `<overlay>/skills/<name>/` | optional dirs | one skill per directory, flat-linked like a shared skill; `setup.sh list-custom-skills` prints the names |
| `<overlay>/hosts/<name>.jsonc` | optional files | host profiles, same schema as `<repo>/hosts/<name>.jsonc`; resolved by the IF-0001 "Host spec" table (the repo profile wins a same-name overlay copy anchored by its absolute path); never linked into `$HOME`; never created by `setup.sh` or the renderer |
| `<overlay>/hooks/<name>` | optional files | hook scripts, flat-linked to `~/.config/agent-events/hooks/<name>` on every link, never group-filtered; `*.json` entries are config, not hooks: skipped by the link and the collision scan; a name shared with `<repo>/hooks/<name>` exits 1 `Custom hook name collision: <name>` before anything is linked (IF-0005 hooks, REQ-EVT-017; script resolution IF-0007) |
| `<overlay>/agent-events.json` | optional file | event → script config, symlinked to `~/.config/agent-events/config.json` (IF-0009); merged after the repo default `~/.config/agent-events/defaults.json` (`<repo>/hooks/agent-events.json`, linked on every link); when absent, a symlink there under `<overlay>` is removed and a real file or foreign symlink is untouched |

### Installed by `setup.sh link` (per tool, after its repo entries)

| Tool | Prompt link | Skill link destination |
| --- | --- | --- |
| opencode | `~/.config/opencode/LOCAL.md` → `<overlay>/AGENTS.md` | `~/.config/opencode/skills/<name>` |
| claude | `~/.claude/LOCAL.md` → `<overlay>/AGENTS.md` | `~/.claude/skills/<name>` |
| codex | none (text rendered into config, below) | `~/.agents/skills/<name>` |

| Rule | Source |
| --- | --- |
| prompt link only when `AGENTS.md` exists; when it is absent, a symlink at that path pointing under `<overlay>` is removed and a real file or foreign symlink there is left untouched | IF-0005 |
| skill link is made for every directory entry under `<overlay>/skills/`, not filtered by `--group` or `SKILL_GROUP` | IF-0005 |
| collision with a shared repo skill (`skills/*/<name>`), or with a named selected tool's own skill (`codex/skills/<name>`), is scanned for every overlay name before anything is linked and exits 1 with `Custom skill name collision: <name>`; that run writes nothing | IF-0005 |
| where a link is created, destination rules follow IF-0001a: already-correct link skipped; foreign symlink replaced, no backup; real file/dir renamed `<path>.bak` | IF-0001a |
| a symlink whose target lies under `<overlay>` is "ours" for in-place replacement by the repo-entry pass, is removed only when its source is gone (or the overlay is absent), and is never group-filtered; a name shared with a repo skill is caught by the collision scan, which runs first and writes nothing | IF-0001a, IF-0005 |
| the custom phase runs after a tool's repo entries and does not use the `file` entry path (a missing overlay source is never exit 2) | IF-0005 |
| `--dry-run` prints `Would link` / `Would remove` lines for these actions and writes nothing | IF-0001 |

### Fixed include hooks in the general sources

| Source | Line |
| --- | --- |
| `opencode/opencode.jsonc` | top-level `"instructions": ["~/.config/opencode/LOCAL.md"]` |
| `claude/CLAUDE.md` | final line `@~/.claude/LOCAL.md` |
| Codex (renderer) | `developer_instructions` = general value + `"\n\n"` + trimmed `<overlay>/AGENTS.md` when the file exists and is non-empty; else the general value unchanged. Rewritten as one assignment through the TOML string encoder, so quotes, backslashes, and newlines stay valid TOML |

The two tool-side hooks are unconditional: both tools skip a missing include
file (opencode docs, Claude Code memory docs; see ADR-0007). Changing
`AGENTS.md` after a render makes `render --check` exit 1 for Codex and
`--dry-run` print the diff.

## IF-0006 — remembered UI selection (`<repo>/.ui-state`)

A hidden file at the repository root, listed in `.gitignore`, written only by
`scripts/setup-ui.sh` (MOD-0004). Full design in
`architecture/modules/setup-ui.md`.

### Format

| Rule | Value |
| --- | --- |
| lines | `key=value`, one per key, newline-terminated; read with bash builtins, never `sourced` |
| keys | `host`, `tools`, `groups`; any other key is ignored |
| `host` | `none`, a host spec printed by `setup.sh list-hosts` (bare name or absolute profile path), or an absolute path to an existing regular profile file whose text matches the picker's host-word charset (MOD-0004 "Host entries") |
| `tools` | checked tool names in `UI_TOOLS` order, joined with `,` |
| `groups` | `all` when every group box was checked, else checked names in `list-groups` order, joined with `,` |

### Read

| Rule |
| --- |
| a missing, unreadable, or symlinked file is empty state; no message, no error |
| a line with no `=`, an empty value, or an unknown key is ignored |
| a field that fails validation (a host that is not `none`, not a `list-hosts` spec, and not an existing absolute profile file whose text matches the picker's host-word charset; an unknown or empty group or tool name; `all` combined with a name) is ignored and its default applies; other fields are unaffected |
| a bad state field never exits non-zero; a bad `--host`/`--group` flag or environment seed still exits 1 (IF-0001) |
| `--print-plan` and the picker seed from the same chain: flag > env > state > default |

### Write

| Rule |
| --- |
| written after a run inside the UI whose child exits 0, mode `setup`, `render`, `pull`, or `full`, with `--dry-run` off |
| `setup` and `full` write `host`, `tools`, `groups`; `render` and `pull` write `host` only; `check`, a dry run, a failed child, and a quit write nothing |
| a field the run did not use keeps its previous value; the file is re-read at write time and only used keys are replaced |
| a write failure, a read-only repo, a symlink, a directory, or a non-regular file (e.g. a FIFO) at the path is ignored with no output: the result line and exit code are unchanged |
| last writer wins |

## IF-0007 — `scripts/agent-events.py`

The event script invoked by the three tools' hooks, and the monitor command.
Design: `requirements/features/agent-events.md`; record, config, and state
formats: IF-0009 in `schemas.md`.

### Grammar

| Input | Result |
| --- | --- |
| `emit --tool <t> --event <signal>` | append one record and run mapped scripts; `--tool` is `opencode`, `claude`, or `codex` |
| `monitor [--json]` | one-shot table or JSON array of session rows |
| `--help`, `-h` | usage on stdout, exit 0 |
| unknown subcommand, unknown `--tool`, missing `--event`, missing `--tool`, unknown `monitor` option | message on stderr, exit 2, nothing written |
| `emit --tool opencode` | `--event` is a canonical event name (IF-0009) |
| `emit --tool claude` or `codex` | `--event` is the native hook event name (IF-0008) |

### `emit` behaviour

| Step | Rule |
| --- | --- |
| read | read all of stdin; empty stdin counts as `{}`; malformed JSON or JSON that is not an object is a tool-facing failure (exit 0) |
| map | per IF-0008 and the feature mapping tables; no mapping (including `SessionStart` source `compact`/`clear`) → write nothing, run nothing, exit 0 |
| state dir | `${XDG_STATE_HOME:-$HOME/.local/state}/agent-events`; empty `XDG_STATE_HOME` uses the fallback; created mode 0700 when missing |
| file | `<state dir>/<tool>-<session>.jsonl`; `<session>`: characters outside `[A-Za-z0-9._-]` → `_`, first 100 chars kept; absent or empty → `unknown` |
| append | one line of at most 8192 bytes, `O_APPEND`, one write call; nothing buffered across calls |
| prune | only after a successful append: `unlink` each `*.jsonl` in the state dir with mtime older than 7 days; ignore every error; a failed append prunes nothing |
| scripts | config IF-0009: read `<config dir>/defaults.json` then `<config dir>/config.json`, each validated on its own, and concatenate the entries for the canonical event defaults first; run them in that order; argv from `cmd`, a bare `cmd[0]` resolved to `<config dir>/hooks/<cmd[0]>` when that file exists else `PATH`; stdin the record line; env adds `AGENT_EVENTS_TOOL`, `AGENT_EVENTS_EVENT`, `AGENT_EVENTS_SESSION` (raw session id); cwd the state dir; per script `timeout_s` (default 5, 1–60); total budget `total_timeout_s` (from a valid `config.json` that sets it, else a valid `defaults.json`, else 10; 1–60) from the start of the script phase, no new script starts once spent; kill at the limit; ignore exit status; child stdout and stderr to `DEVNULL` |
| fail-open | any error before or during append, prune, config read, or script run → exit 0, nothing on stdout or stderr |

### `monitor` behaviour

| Rule | Value |
| --- | --- |
| input | every `<state dir>/*.jsonl`; a file with no valid record is skipped |
| record | last line that parses as a JSON object with `event` and `session_id`; malformed or partial lines skipped |
| state | IF-0009 state table; `STALE` replaces `WORKING` only, when `now - ts > 900` |
| order | state in the order `NEEDS-APPROVAL`, `NEEDS-ANSWER`, `WORKING`, `FAILED`, `STOPPED`, `STALE`, `ENDED`; inside a state newest `ts` first, then session id ascending |
| text header | columns left-aligned and space-padded to widths `STATE` 14, `TOOL` 8, `SESSION` 8, `AGE` 5, `DIR` 40, `TITLE` 40, separated by two spaces; the last column is not padded |
| `SESSION` | first 8 characters of `session_id` |
| `AGE` | compact duration: `45s`, `4m`, `2h`, `3d`; floor; next unit at 60 |
| `DIR` | `cwd` truncated from the left to 40 characters including a leading `…`; `null` → `-` |
| `TITLE` | first question text of `agent.ask`, else `title`, else `-`; truncated right to 40 characters including a trailing `…` |
| `--json` | stdout is one JSON array of `{state, tool, session_id, ts, age_s, cwd, title, event, data}`; missing string fields are `null` |
| empty | missing or empty state dir: `no sessions` (text) or `[]` (`--json`), exit 0 |
| exit | 0 for every monitor result, including unreadable files; 2 for an unknown option |

## IF-0008 — agent hook wiring (external tool boundaries)

The hook entries this repo installs, and the native payload fields `emit`
reads. Hook formats: Claude Code (`code.claude.com/docs/en/hooks`), Codex
hooks doc and source, OpenCode plugin API
(`opencode.ai/docs/build/plugins/server`); checked 2026-12-31.

### Command string

Every handler command is one shell string:

    python3 "${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py" emit --tool <tool> --event <EventName> >/dev/null 2>&1 || true

The trailing redirect and `|| true` are part of the contract: they force
exit 0 and empty output when Python cannot start or the script is missing, so
a hook can never block a tool call or prompt. The path uses the same
`XDG_CONFIG_HOME` fallback as `setup.sh link` and `emit`, so all three resolve
the same directory. `--event` is the native hook event name shown in the
tables below.

### Claude Code — `claude/settings.json`

Top-level `"hooks"` object, one array per event, one matcher group, one
handler per group. Events with a matcher carry `"matcher"`; events without one
omit the key. No `"timeout"` field.

```jsonc
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "AskUserQuestion",
        "hooks": [ { "type": "command", "command": "python3 \"${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py\" emit --tool claude --event PreToolUse >/dev/null 2>&1 || true" } ] }
    ],
    "Stop": [
      { "hooks": [ { "type": "command", "command": "python3 \"${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py\" emit --tool claude --event Stop >/dev/null 2>&1 || true" } ] }
    ]
  }
}
```

| Event | Matcher |
| --- | --- |
| `PreToolUse` | `AskUserQuestion` |
| `PermissionRequest`, `PostToolUse`, `Stop`, `StopFailure`, `Interrupt`, `SessionStart`, `SessionEnd`, `UserPromptSubmit` | omitted |

Exactly those nine events, one handler each. No other event or matcher is
added.

### Codex CLI — `codex/config.toml`

One array-of-tables per event, then one handler table per event:

```toml
[[hooks.PreToolUse]]
matcher = "^request_user_input$"

[[hooks.PreToolUse.hooks]]
type = "command"
command = 'python3 "${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py" emit --tool codex --event PreToolUse >/dev/null 2>&1 || true'

[[hooks.Stop]]

[[hooks.Stop.hooks]]
type = "command"
command = 'python3 "${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py" emit --tool codex --event Stop >/dev/null 2>&1 || true'
```

| Event | Matcher |
| --- | --- |
| `PreToolUse` | `^request_user_input$` |
| `PermissionRequest`, `PostToolUse`, `Stop`, `Interrupt`, `SessionStart`, `SessionEnd`, `UserPromptSubmit` | key omitted |

Exactly those eight events, one handler each.

### Payload fields `emit` reads

Claude Code and Codex (native hook JSON on stdin; Codex field names assumed
equal to Claude Code's, RISK-EVT-4):

| Canonical field | Source |
| --- | --- |
| `session_id` | `session_id` |
| `cwd` | `cwd` |
| `title` | `session_title` when present, else `null` |
| `parent_id` | absent → `null` (no hook field used) |
| `agent.stop` outcome | event name: `Stop` → `ok`, `StopFailure` → `failed`, `Interrupt` → `interrupted` |
| `agent.ask` questions | `PreToolUse` with `tool_name == "AskUserQuestion"` (Claude) or `"request_user_input"` (Codex); from `tool_input.questions[]`, each item's `header`, `question`, and `options` (a string or an object with `label`); any other `tool_name` → unmapped |
| `permission.ask` tool | `tool_name` of `PermissionRequest`, else `null` |
| `SessionStart` filter | `source` in `startup`, `resume`, `fork` → `session.start`; `compact`, `clear` → unmapped |
| `turn.resume` | `PostToolUse`, any `tool_name` |

OpenCode — the plugin (MOD-0007) sends one JSON object as stdin and the
canonical event name as `--event`:

```json
{"session_id": "ses_abc", "cwd": "/work/p", "title": "fix hooks", "parent_id": null,
 "data": {"questions": [{"header": "Scope", "prompt": "Which tools?", "options": [{"label": "a"}]}]}}
```

| Key | Rule |
| --- | --- |
| `session_id` | required; the plugin reads it from the event or the tool hook context (`sessionID`) and sends it as `session_id` |
| `cwd` | optional string from `location.directory`; absent → `null` |
| `title` | optional string from `session.created` `title`; absent → `null` |
| `parent_id` | optional string from `parentID`; absent → `null` |
| `data.questions` | from the `question` tool input: each item's `header`, `prompt` (or `question` when `prompt` is absent), `options` (strings or `{label}`) |
| `data.outcome` | `ok` / `failed` / `interrupted`, by the signal |
| `data.tool` | from `permission.asked` when it names a tool, else `null` |
| other keys | ignored (`emit` does not read `sessionID` from the payload) |
