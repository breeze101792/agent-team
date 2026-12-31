# Test cases

Every case runs inside a fresh sandbox (`architecture/modules/harness.md`).
"Run" is the argv passed to `Sandbox.run`; `setup <args>` means
`["setup", <args>]` → `bash setup.sh <args>`, `render <args>` means
`["render", <args>]` → `python3 scripts/render-configs.py <args>`, `sync <args>`
means `["sync", <args>]` → `python3 scripts/sync-agents.py <args>`. `sb` is the
sandbox root; a path like `home/.claude/settings.json` is under `<sb>`.

`host` means the fixture profile `fixture`; the sandbox `repo/hosts/` holds
only the two fixture profiles from `tests/profiles/` (`fixture.jsonc` and
`other.jsonc`), never the user's `hosts/`; `pull` list = whatever
`tests/profiles/fixture.jsonc` names. Every case that asserts a fake was *not*
invoked sets `FAKE_OLLAMA_LOG=sb/ollama.log` (an absolute sandbox path) and
asserts the file is absent; a single fake `ollama` call is recorded as
`pull <model>`.

## A — harness self-tests and clean baseline (T-0001…T-0009)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0001 | REQ-TEST-020 | pristine copy | `setup sync` | exit 0, stdout has no `drift` line |
| T-0002 | REQ-TEST-020 | pristine copy | `sync audit` | exit 0, "carries only its own tool's keys and no model" |
| T-0003 | REQ-TEST-020 | pristine copy | `setup list-groups` | exit 0; `core  9`, `web  2`, `nas  1`, `all  12`, members in group order |
| T-0004 | REQ-TEST-002, REQ-TEST-022 | after `create()` | inspect `repo/`; `harness._copy_ignore` at the repo root and in a nested directory with `.ui-state` and `hosts` in the name list | root `.git`, `.claude`, `.codex`, `.omx`, `.ui-state`, `docs`, `tests` and every `__pycache__` absent; `repo/codex/skills/docs` present; `repo/hosts/` holds only `fixture.jsonc` and `other.jsonc`, byte-identical to `tests/profiles/`, and no checked-in user profile is present; the filter returns `.ui-state` and `hosts` at the root and neither in a nested directory |
| T-0005 | REQ-TEST-003 | env `HOME` set to the caller's home | `run(["setup", "help"])` | `HarnessError` before the process starts |
| T-0006 | REQ-TEST-003 | `run` with `PATH` containing `/usr/bin`; `read_text("../x")` | — | `HarnessError` both times |
| T-0007 | REQ-TEST-007 | snapshot; change one byte, change mode, touch a file, add a path, remove a path | `assert_unchanged` | fails naming each change; a no-op passes |
| T-0008 | REQ-TEST-019 | `run(["bash", "-c", "echo o; echo e >&2; exit 3"])` | `run` | `returncode == 3`, stdout/stderr captured, `cwd == repo` |
| T-0009 | REQ-TEST-019 | `close()`; `close(keep=True)` | inspect | first removes the dir; second keeps it and prints the path |

## B — argument parsing and selection (T-0010…T-0024)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0010 | REQ-TEST-005 | — | `setup bogus` | exit 1, "Unknown argument" |
| T-0011 | REQ-TEST-006 | — | `setup link --check` | exit 1, "--check is only valid with render" |
| T-0012 | REQ-TEST-006 | — | `setup render --host fixture --host other` | exit 1 |
| T-0013 | REQ-TEST-006 | — | `setup render --host` | exit 1, "--host needs a value" |
| T-0014 | REQ-TEST-006 | — | `setup link --group core --group web`; `setup link --group` | exit 1 each |
| T-0015 | REQ-TEST-005 | — | `setup render --host nope` | exit 1, names `hosts/nope.jsonc` |
| T-0016 | REQ-TEST-006 | two sandboxes | `setup render --host fixture` vs `setup render --host=fixture` | same exit, same installed bytes |
| T-0017 | REQ-TEST-006 | `HOST_PROFILE=fixture` | `setup render`; then same sandbox `setup render --host other` | first installs the fixture config; second installs the other config (flag wins) |
| T-0018 | REQ-TEST-006 | `SKILL_GROUP=web` | `setup link`; fresh sandbox: `setup link --group core` | env selects web members; the flag selects core members |
| T-0019 | REQ-TEST-007 | — | `setup help` | exit 0, usage text, `assert_unchanged` |
| T-0020 | REQ-TEST-004 | — | `setup` (no command) | exit 0; same effects as `all` (opencode linked) |
| T-0021 | REQ-TEST-004 | — | `setup link foo` | exit 1, "Unknown tool" |
| T-0022 | REQ-TEST-004 | — | `setup list-groups --host nope`; `setup help --host nope` | exit 0 both; host not resolved |
| T-0023 | REQ-TEST-006 | after T-0045 (drift) | `setup render --host fixture --dry-run --check` | exit 1 (`--check` wins over `--dry-run`), `assert_unchanged` |
| T-0024 | REQ-TEST-005 | — | `setup sync --host nope` | exit 2 (everything after `sync` goes to the helper, which rejects `--host`) |

## C — pull (T-0030…T-0037)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0030 | REQ-TEST-004 | `FAKE_OLLAMA_LOG=sb/ollama.log` | `setup pull --host fixture` | exit 0; log lines are `pull <model>` for each entry of `pull`, in order; no target written |
| T-0031 | REQ-TEST-004 | `FAKE_OLLAMA_LOG` set | `setup pull` | exit 0, "nothing to pull", log absent |
| T-0032 | REQ-TEST-007 | `FAKE_OLLAMA_LOG` set | `setup pull --host fixture --dry-run` | exit 0, `Would pull:` per model, log absent, `assert_unchanged` |
| T-0033 | REQ-TEST-005 | sandbox without the `ollama` fake | `setup pull --host fixture` | exit 1, message names `ollama` and `PATH` |
| T-0034 | REQ-TEST-004 | profile `hosts/empty.jsonc` with no `pull`; `FAKE_OLLAMA_LOG` set | `setup pull --host empty` | exit 0, log absent |
| T-0035 | REQ-TEST-005 | `FAKE_OLLAMA_FAIL=7` | `setup all --host fixture` | exit 7 (the fake's own status); `link` never runs — no target written |
| T-0036 | REQ-TEST-005 | profile `hosts/bad.jsonc` with key `"bogus": 1` | `setup pull --host bad` | exit 1, "Cannot read the pull entries" |
| T-0037 | REQ-TEST-005 | remove `repo/scripts/render-configs.py` | `setup pull --host fixture`; `setup render` | exit 1 each, "Render helper not found" |

## D — render and `render-configs.py` (T-0040…T-0069)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0040 | REQ-TEST-012 | fresh `home` | `setup render --host fixture` | exit 0; three targets; modes `0600`, `0600`, `0600`; marker on opencode/codex first line, `_generated` in claude; provider present |
| T-0041 | REQ-TEST-010 | fresh `home` | `setup render` | exit 0; parse each target: no `provider` key in opencode, no `model_providers` table in codex, no host `env` keys in claude |
| T-0042 | REQ-TEST-010 | after T-0040 | `setup render` | exit 2; targets byte-identical; no `.bak` |
| T-0043 | REQ-TEST-010 | after T-0040 | `setup render --host none` | exit 0; provider gone from parsed opencode config; no `.bak` (target was generated) |
| T-0044 | REQ-TEST-007 | after T-0040 | `setup render --host fixture --check` | exit 0, "up to date", `assert_unchanged` |
| T-0045 | REQ-TEST-005 | after T-0040; add a key to `repo/opencode/opencode.jsonc` | `setup render --host fixture --check` | exit 1, diff printed, `assert_unchanged` |
| T-0046 | REQ-TEST-007 | after T-0040; same edit | `setup render --host fixture --dry-run` | exit 0, diff printed, `assert_unchanged` |
| T-0047 | REQ-TEST-013 | profile `hosts/sec.jsonc`: `claude.env.ANTHROPIC_AUTH_TOKEN = "sk-test-SECRET123"`, `claude.env.EXTRA = "sk-test-SECRET456"`; fresh `home` | `setup render --host sec --dry-run`; then `setup render --host sec` | stdout shows `"***"` for both values and contains neither `SECRET123` nor `SECRET456`; installed file contains both real values |
| T-0048 | REQ-TEST-015 | profile `hosts/env.jsonc`: `opencode.model = "${TEST_MODEL}"`, nested `opencode.provider.ollama.options.baseURL = "${TEST_URL}"` | set both → `setup render --host env`; unset one; set to empty `""` | set: both values present. unset: exit 2, names profile, key path, variable, nothing written. empty: same exit 2 |
| T-0049 | REQ-TEST-015, REQ-HOV-001 | `hosts/bad.jsonc` with key `"bogus": 1`; second profile with `"opencode": "x"` | `setup render --host bad`; then the second | each exit 2; first names `bogus`, second names `opencode`; nothing written |
| T-0050 | REQ-TEST-015 | `hosts/broken.jsonc` truncated JSONC | `setup render --host broken` | exit 2, `assert_unchanged` |
| T-0051 | REQ-TEST-009 | corrupt `repo/opencode/opencode.jsonc` (first tool) | `setup render --host fixture` | exit 2; no target written at all |
| T-0052 | REQ-TEST-011 | pre-write foreign `home/.claude/settings.json` `{"mine":true}` | `setup render --host fixture` | exit 0; `.bak` contains the original; target is generated |
| T-0053 | REQ-TEST-011 | T-0052, then make target foreign again | `setup render --host fixture` | `.bak` unchanged; `.bak.1` is the newer original |
| T-0054 | REQ-TEST-011 | pre-create `.bak` and `.bak.1` plus a foreign target | `setup render --host fixture` | new backup is `.bak.2`; earlier two untouched |
| T-0055 | REQ-TEST-011 | target is a symlink to `home/elsewhere.json` | `setup render --host fixture` | target is a regular file; `home/elsewhere.json` unchanged |
| T-0056 | REQ-TEST-009 | `FAKE_OPENCODE_MODE=fail` | `setup render --host fixture` | exit 2, no target written, no `.bak` |
| T-0057 | REQ-TEST-009 | `FAKE_OPENCODE_MODE=noread` | `setup render --host fixture` | exit 2, "did not load" |
| T-0058 | REQ-TEST-009 | `FAKE_OPENCODE_MODE=invalid` | `setup render --host fixture` | exit 2, "rejected part of the composed config" |
| T-0059 | REQ-TEST-009 | `FAKE_OPENCODE_MODE=unsupported` | `setup render --host fixture` | exit 0, targets installed |
| T-0060 | REQ-TEST-009 | sandbox without the `opencode` fake | `setup render --host fixture` | exit 0; stderr says the config was not verified; targets installed |
| T-0061 | REQ-TEST-008 | after T-0040; snapshot | `setup render --host fixture` | exit 0, `assert_unchanged` (mtime unchanged) |
| T-0062 | REQ-TEST-004 | fresh `home` | `render --host fixture codex` | exit 0; only `home/.codex/config.toml` exists |
| T-0063 | REQ-TEST-004 | — | `render --print-target claude`; `render --print-marker claude` | prints `<sb>/home/.claude/settings.json`; prints the `_generated` marker |
| T-0064 | REQ-TEST-006 | after T-0045 (drift) | `render --host fixture --verify` | exit 0, "verified", `assert_unchanged` (installs nothing) |
| T-0065 | REQ-TEST-004 | — | `render bogus`; `render --host nope` | exit 2 each, error on stderr |
| T-0066 | REQ-TEST-021 | corrupt `repo/claude/settings.json` (second tool) | `setup render --host fixture` | exit 2; opencode target installed; claude and codex targets absent |
| T-0067 | REQ-TEST-009 | — | `render --host fixture --verify claude` | exit 2 (`--verify` needs the opencode target) |
| T-0068 | REQ-TEST-011 | foreign `home/codex/config.toml`; no `--backup-if-foreign` | `render --host fixture codex` | exit 0; target overwritten; no `.bak` |
| T-0069 | REQ-TEST-004 | fresh `home` | `render --repo <sb>/repo --host fixture codex` | exit 0; same result as without `--repo` |

## E — link and list-groups (T-0070…T-0096)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0070 | REQ-TEST-004 | fresh `home` | `setup link` | exit 0; `~/.config/opencode/{AGENTS.md,agents,skills,commands,plugins}` links + `opencode.jsonc`; `home/.claude`, `home/.codex` absent |
| T-0071 | REQ-TEST-004 | fresh `home` | `setup link claude,codex --host fixture` | claude and codex trees exist; `home/.config/opencode` absent |
| T-0072 | REQ-TEST-004 | as T-0070 | harness `readlink` on each link under `home/.config/opencode` | every link resolves into `<sb>/repo`, never the real repo |
| T-0073 | REQ-TEST-004 | fresh `home` | `setup link` | `home/.config/opencode/skills` has 6 links, one per shared skill, flat |
| T-0074 | REQ-TEST-004 | fresh `home` | `setup link codex` | `home/.agents/skills` has 11 links: 6 shared + `design docs hire implement testarch` |
| T-0075 | REQ-TEST-008 | after T-0070; snapshot | `setup link` | exit 0, `assert_unchanged` |
| T-0076 | REQ-TEST-011 | symlink `home/.config/opencode/AGENTS.md` → `/tmp/elsewhere` | `setup link` | replaced with link to repo, no `.bak` |
| T-0077 | REQ-TEST-011 | real file at `home/.config/opencode/AGENTS.md` | `setup link` | moved to `.bak`, link created |
| T-0078 | REQ-TEST-011 | `home/.config/opencode/skills` is a symlink to repo `skills/` | `setup link` | becomes a real dir with per-entry links |
| T-0079 | REQ-TEST-011 | real file at `home/.config/opencode/skills/staffing` | `setup link` | moved to `staffing.bak`, link to repo skill |
| T-0080 | REQ-TEST-006 | fresh `home` | `setup link --group core` | 4 core skills + 6 core commands linked; `webapp-design`, `webapp`, `private-search` absent; `home/.config/opencode/plugins/agent-identity.ts` absent (plugin is in no group) |
| T-0081 | REQ-TEST-006 | full link, then add foreign `local.md` in the skills dir | `setup link --group core` | web and nas links and the plugin link removed; `local.md` kept |
| T-0082 | REQ-TEST-006 | fresh `home` each | `--group web`; `--group nas`; `--group core,web`; `--group=web` | exit 0, membership matches `list-groups` |
| T-0084 | REQ-TEST-006 | — | `setup link --group all,web` | exit 1, "cannot be combined" |
| T-0085 | REQ-TEST-006 | — | `setup link --group bogus` | exit 1, lists available groups |
| T-0086 | REQ-TEST-006 | — | `setup link --group ""` | exit 1, "Empty skill group name" |
| T-0087 | REQ-TEST-007 | fresh `home` | `setup link --dry-run` | exit 0, "Would …" lines, `assert_unchanged` |
| T-0088 | REQ-TEST-009 | `FAKE_OPENCODE_MODE=fail` | `setup link` | exit 2; no opencode link created (render runs first) |
| T-0089 | REQ-TEST-004 | delete `repo/claude/commands` | `setup link claude` | exit 2, "Source not found for claude"; claude config and agents linked, commands dir absent |
| T-0090 | REQ-TEST-004 | add `repo/codex/skills/staffing` | `setup link codex` | exit 1, "Skill name collision" |
| T-0091 | REQ-TEST-004 | add `repo/codex/skills/orphan` | `setup link codex` | exit 1, "in no group" |
| T-0092 | REQ-TEST-007 | — | `setup list-groups` | exit 0, `assert_unchanged` |
| T-0093 | REQ-TEST-004 | delete `repo/claude/agents` | `setup link claude` | exit 0; the source dir is created in the repo copy and linked |
| T-0094 | REQ-TEST-004 | delete `repo/claude/CLAUDE.md` | `setup link claude` | exit 2, "Source not found" |
| T-0095 | REQ-TEST-011 | real file at `home/.config/opencode/skills` | `setup link` | file moved to `skills.bak`; real dir with links |
| T-0096 | REQ-TEST-011 | ghost symlink `home/.config/opencode/skills/ghost` → `<sb>/repo/skills/core/ghost` (absent) | `setup link` | ghost link removed |

## F — sync (T-0100…T-0121)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0100 | REQ-TEST-007 | pristine copy | `sync list` | exit 0; header + one row per source agent; `build`, `design`, `plan` show `missing` in both columns, every other agent `ok`; `assert_unchanged` |
| T-0101 | REQ-TEST-005 | append a line to `repo/claude/agents/code-reviewer.md` body | `setup sync`; then `sync check code-reviewer` | exit 1 both, names `code-reviewer`, `claude`, field `body` |
| T-0102 | REQ-TEST-007 | as T-0101 | `sync apply code-reviewer --dry-run` | exit 0, diff shown, `assert_unchanged` |
| T-0103 | REQ-TEST-004 | as T-0101 | `sync apply code-reviewer` | exit 0, "clean"; claude mirror body equals source |
| T-0104 | REQ-TEST-006 | drift both mirrors of `code-reviewer` | `sync apply code-reviewer --tool claude` | claude fixed; codex still drifted |
| T-0105 | REQ-TEST-004 | drift one agent | `sync apply --all` | exit 0; warning about `--all` printed |
| T-0106 | REQ-TEST-005 | — | `sync apply` | exit 2, "name at least one agent" |
| T-0107 | REQ-TEST-005 | — | `sync apply bogus` | exit 2, "unknown agent" |
| T-0108 | REQ-TEST-006 | — | `sync --tool claude check` | exit 2 (argparse usage) |
| T-0109 | REQ-TEST-006 | drift claude mirror only | `sync check code-reviewer --tool codex` | exit 0 (codex only checked) |
| T-0110 | REQ-TEST-014 | add `mode: primary` in `repo/claude/agents/code-reviewer.md` frontmatter | `sync audit`; `setup sync` | exit 1 both, "foreign key: `mode`" |
| T-0111 | REQ-TEST-014 | add `model = "x"` as a top-level key above the first table of `repo/codex/agents/code-reviewer.toml` | `sync audit` | exit 1, "`model` key" |
| T-0112 | REQ-TEST-014 | append the fixture profile's model ID `fixture-model-alpha:13b` to `repo/opencode/agents/code-reviewer.md` body | `sync audit` | exit 1, "model: `fixture-model-alpha:13b` is a host model ID" |
| T-0113 | REQ-TEST-014 | insert "`task` tool" inside the `developer_instructions = """…"""` block of `repo/codex/agents/code-reviewer.toml` | `sync audit` | exit 0, status `warn` for `codex` |
| T-0114 | REQ-TEST-014 | add `repo/hosts/broken.jsonc` with invalid JSON | `sync audit` | exit 2, error names the profile |
| T-0115 | REQ-TEST-014 | delete `repo/hosts/` | `sync audit` | exit 2, "no host profiles to audit against" |
| T-0116 | REQ-TEST-004 | drift `code-reviewer` body; note `tools:` line in claude mirror, `name` in codex TOML | `sync apply code-reviewer` | both non-description frontmatter values unchanged |
| T-0117 | REQ-TEST-006 | drift codex mirror only | `sync check --tool claude` | exit 0 |
| T-0118 | REQ-TEST-005 | delete `repo/scripts/sync-agents.py` | `setup sync` | exit 1, "Sync helper not found" |
| T-0119 | REQ-TEST-007 | drift `code-reviewer`; `FAKE_*` unset | `setup sync --dry-run apply code-reviewer`; fresh sandbox `setup --dry-run sync apply code-reviewer` | exit 0 each, diff shown, `assert_unchanged` |
| T-0120 | REQ-TEST-014 | add `mode: primary` to the claude mirror of `code-reviewer` | `setup sync apply code-reviewer` | exit 1 (post-apply audit fails); mirror body still updated |
| T-0121 | REQ-TEST-014 | same as T-0120 | `setup sync apply code-reviewer --dry-run` | exit 0, no audit runs, `assert_unchanged` |

## G — all (T-0130…T-0132)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0130 | REQ-TEST-004 | `FAKE_OLLAMA_LOG=sb/ollama.log` | `setup all --host fixture` | exit 0; log lines `pull <model>` equal the `pull` list; opencode linked and config installed |
| T-0131 | REQ-TEST-007 | fresh `home`; `FAKE_OLLAMA_LOG` set | `setup all --host fixture --dry-run` | exit 0, log absent, `assert_unchanged` |
| T-0132 | REQ-TEST-004 | fresh `home`; `FAKE_OLLAMA_LOG` set | `setup all` | exit 0, log absent, opencode linked |

## H — bash 3.2 compatibility (T-0140…T-0143)

Static checks read the checked-in `setup.sh` through `compat.py`; the one
sanctioned exemption from the sandbox rule (`architecture/overview.md`).

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0140 | REQ-TEST-016 | — | `bash -n setup.sh` in a sandbox | exit 0 |
| T-0141 | REQ-TEST-016 | read the checked-in `setup.sh` | `compat.violations(text)` | `[]` |
| T-0142 | REQ-TEST-016 | one fixture per MOD-0003 rule, plus a comment naming each | `compat.violations` | each fixture reported with its line; comment-only and empty text clean |
| T-0143 | REQ-TEST-016 | read line 1 of `setup.sh` | — | `#!/usr/bin/env bash` |

## I — real binary, opt-in (T-0150)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0150 | REQ-TEST-017 | `RUN_REAL_VERIFY=1`; host `opencode` resolved via `shutil.which`; sandbox created with that binary symlinked to `sb/bin/opencode` and the host `PATH` appended after `sb/bin` (the sanctioned guard exception) | `render --host fixture --verify` | exit 0, "verified", `assert_unchanged`. No variable: skip naming `RUN_REAL_VERIFY`. Variable set, no host binary: skip |

## J — `ui` front end (T-0160…T-0169)

The interactive path needs a pty and is not driven here (ADR-0006). These
cases cover the contract of `setup.sh ui` and the composed plan, and each
dumped plan line is executed in the sandbox.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0160 | REQ-UI-001 | no TTY (default sandbox stdio); `TERM=dumb` and `TERM=xterm` both | `setup ui` | exit 1, stderr `ui needs a terminal`, `assert_unchanged` |
| T-0161 | REQ-UI-002 | `FAKE_OLLAMA_LOG=sb/ollama.log`; `HOST_PROFILE=fixture` | `setup ui --print-plan`, then run every printed line in a fresh sandbox | 5 lines in mode order (setup, render, pull, full, check); every comma-separated part of every word matches `^[A-Za-z0-9._-]+$`; executing each gives the IF-0001 effect of its mode and exit 0 (check: 0 with fresh targets) |
| T-0162 | REQ-UI-003 | fresh sandbox, no host seeded | `setup ui --print-plan` | every printed line carries `--host none`; `pull` and `full` lines absent |
| T-0163 | REQ-UI-004 | `SKILL_GROUP=core`; `HOST_PROFILE=fixture` | `setup ui --print-plan`, then execute the `setup` line | line contains `--group core`; execution links core members and removes a previously linked `web` member |
| T-0164 | REQ-UI-005 | — | `setup ui --host nope --print-plan`; `setup ui --group nope --print-plan` | exit 1 each, message names the bad value, `assert_unchanged` |
| T-0165 | REQ-UI-002 | `HOST_PROFILE=fixture`; drift the installed opencode target after a render | `setup ui --print-plan`, execute the `check` line | line is `render --check --host fixture`; execution exits 1 |
| T-0166 | REQ-UI-006 | `HOST_PROFILE=fixture`; `FAKE_OLLAMA_LOG` set | `setup ui --print-plan --dry-run`, then execute every printed line | every line except `check` ends with `--dry-run`; nothing written, no pull |
| T-0167 | REQ-UI-007 | read `setup.sh help`; create all three config directories under `home` so detection yields the full set | compare its `Available: claude, opencode, codex` set with the tools appearing in the plan | equal sets |
| T-0168 | REQ-UI-008 | read checked-in `scripts/setup-ui.sh`; fixtures for every MOD-0003 rule, including `fractional read -t` and `realpath` | `bash -n` in a sandbox; `compat.violations` | exit 0; `[]` for the script, and each fixture reported once with its label |
| T-0169 | REQ-UI-009 | — | `setup ui --host fixture --print-plan` (flag, not env) | plan lines carry `--host fixture`; executing the `setup` line links and renders as IF-0001 |
| T-0170 | REQ-UI-005 | `repo/hosts/a b.jsonc` with the stem as `HOST_PROFILE`; a second sandbox whose `repo/setup.sh` is a shim that fails `list-groups` with exit 3 | `setup ui --print-plan` in each | exit 2, stderr `Invalid plan word: a b` / the shim's stderr plus `list-groups failed; cannot build the group table`; tree unchanged |
| T-0171 | REQ-UI-004 | `HOST_PROFILE=fixture` | `setup ui --group nas,core --print-plan`, then execute the `setup` line | the composed word is `--group core,nas` (canonical order); execution links exactly the core and nas members |
| T-0172 | REQ-UI-004 | `HOST_PROFILE=fixture` | `setup ui --group core,web,nas --print-plan`, then execute the `setup` line | no line contains `--group`; execution links every shared skill |

## K — default entry, detection, and defaults (T-0180…T-0191)

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0180 | REQ-UI-010 | piped stdio (no TTY), `FAKE_OLLAMA_LOG` set | `setup` (no command) | runs `all`: models pulled, opencode linked, exit 0 — unchanged from before the UI existed |
| T-0181 | REQ-UI-010 | a pty pair as stdin/stdout created with the stdlib `pty` module, window 100x40 via `TIOCSWINSZ`, `TERM=xterm`, fresh `home`, `FAKE_OLLAMA_LOG` set | `setup` (no command), then write `q` to the pty | exit 0; the frame fills the terminal: every painted line is exactly `COLUMNS` wide, painted rows == `LINES`, first line is the top border and last line the bottom border (`╔…╗`/`╚…╝` under a UTF-8 locale, `+` under `LC_ALL=C`); contains no `[INFO]  Linked`; the tree is unchanged — the UI ran, not `all` |
| T-0182 | REQ-UI-011 | `home/.claude/` exists, no other probe; `HOST_PROFILE=fixture` | `setup ui --print-plan` | the `setup` and `full` lines name only `claude`; the opencode config target is not written when that line executes |
| T-0183 | REQ-UI-012 | `HOST_PROFILE=fixture`; no `SKILL_GROUP` | `setup ui --print-plan` | `setup` and `full` carry `--group core`; `render`/`pull`/`check` carry no `--group` |
| T-0184 | REQ-UI-011 | an `opencode` fake on `PATH` only, empty `home`; then the same with `home/.config/opencode/` instead | `setup ui --print-plan` in each | both name `opencode` alone: the binary probe and the config-directory probe each count as detected |
| T-0185 | REQ-UI-011 | `fakes=()` and an empty `home`, so the probe finds nothing | `setup ui --print-plan` with `HOST_PROFILE=fixture` | the `setup` and `full` lines name all three tools; nothing was probed onto disk |
| T-0186 | REQ-UI-013 | pty window 20x40, `TERM=xterm` | `setup` (no command) | exit 1, stderr `ui needs at least 40 columns (have 20)`, no frame painted, tree unchanged |
| T-0187 | REQ-UI-013 | pty window 80x7, `TERM=xterm` | `setup` (no command) | exit 1, stderr `ui needs at least 8 rows (have 7)`, no frame painted, tree unchanged |
| T-0188 | REQ-UI-014 | pty window 100x40; screen emulator over the byte stream | `setup`, then `j`, then `q` | after the first frame there is no `\e[H\e[J`; exactly two `\e[<row>;1H` writes, at the old and new cursor rows; the emulated screen is a full frame with the marker one row lower and all other rows byte-identical |
| T-0189 | REQ-UI-014 | pty window 80x24 | `setup`, resize to 100x40 (ioctl + `SIGWINCH`), then `q` | the first frame is 24x80; after the resize a full `\e[H\e[J` repaint occurs and the final screen is 40 rows of 100 columns with intact borders |
| T-0190 | REQ-UI-014 | pty window 80x24 | `setup`, resize to 30x10 (ioctl + `SIGWINCH`) | exit 1, stderr `ui needs at least 40 columns (have 30)`, no frame painted after the resize, tree unchanged |
| T-0191 | REQ-UI-014 | pty window 100x40, `TERM=xterm`, UTF-8 locale | `setup`, idle for 2.5 s (two key-read ticks, no key), then `q` | exit 0; the quit key is read after the idle wait, so the picker survived both ticks; the screen is still the full frame; tree unchanged |

## L — custom overlay (T-0200…T-0217)

Fixture "overlay" is `<sb>/custom_llm/AGENTS.md` plus skill dirs under
`<sb>/custom_llm/skills/`; the default location is `<repo>/../custom_llm`.
`LOCAL.md` is `home/.config/opencode/LOCAL.md` or `home/.claude/LOCAL.md`.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0200 | REQ-OVL-001, REQ-OVL-008 | no `custom_llm/` in the sandbox | `setup link opencode,claude,codex --host fixture --dry-run`, then the same without `--dry-run` | dry run exit 0 with `Would create custom overlay`, tree unchanged; real link exit 0, `custom_llm/skills` exists, `AGENTS.md` absent, no `LOCAL.md` under `home`, codex `developer_instructions` equals the general value |
| T-0201 | REQ-OVL-002, REQ-OVL-003, REQ-OVL-008 | `custom_llm/AGENTS.md`; `custom_llm/skills/one/SKILL.md`, `two/SKILL.md` | `setup link opencode,claude,codex --host fixture` | exit 0; both `LOCAL.md` are symlinks to the absolute `<sb>/custom_llm/AGENTS.md` (no `..` in the link text); all three skill dirs carry `one` and `two` as symlinks to `<sb>/custom_llm/skills/{one,two}` beside the repo skill links |
| T-0202 | REQ-OVL-001 | real overlay `<sb>/overlay-real` with `AGENTS.md` text `ELSE`, reached through the symlink `<sb>/elsewhere`; `CUSTOM_LLM_DIR=<sb>/elsewhere` (absolute); no `custom_llm/` | `setup link opencode,codex --host fixture`; then delete `overlay-real/AGENTS.md` and `setup link opencode` again | first: exit 0, `LOCAL.md` is an absolute link to `<sb>/overlay-real/AGENTS.md` with no `..`, rendered `config.toml` ends with `ELSE`; second: exit 0 and `LOCAL.md` removed (symlinked overlay resolved) |
| T-0203 | REQ-OVL-002 | overlay with `AGENTS.md` text `HOST-NOTE`; fresh `home` | `setup link opencode,claude,codex --host fixture` | parsed `opencode.jsonc` `instructions` contains `~/.config/opencode/LOCAL.md`; `claude/CLAUDE.md` (read through the link) last non-empty line is `@~/.claude/LOCAL.md`; rendered `config.toml` `developer_instructions` starts with the general text, then one blank line, then `HOST-NOTE` |
| T-0204 | REQ-OVL-002 | overlay with `skills/one/SKILL.md` only | `setup link opencode,claude,codex --host fixture` | exit 0; `one` linked in all three skill dirs; no `LOCAL.md`; codex `developer_instructions` equals the general value |
| T-0205 | REQ-OVL-003 | overlay with `skills/one/SKILL.md`; fresh `home` | `setup link --group core --host fixture`; then add `AGENTS.md`, full `setup link`, then `setup link --group core`; fresh sandbox `SKILL_GROUP=web` `setup link claude` | `one` linked in the selected tools; repo web/nas links absent as under `--group core`; a group-selected run keeps the overlay `LOCAL.md` and `one` links it did not create |
| T-0206 | REQ-OVL-004 | overlay skills `one` and `staffing` (shared repo skill); second sandbox overlay skills `one` and `design` (Codex own skill); fresh `home` in both | `setup link opencode,codex --host fixture` in the first; `setup link codex --host fixture` in the second | exit 1 both, stderr `Custom skill name collision: staffing` / `design`; neither `one` nor the colliding name linked as a custom skill |
| T-0207 | REQ-OVL-005 | T-0201 linked; then remove `custom_llm/skills/two` and `custom_llm/AGENTS.md`; add foreign symlink `home/.claude/skills/mine.md` and real dir `home/.claude/skills/note` | `setup link opencode,claude,codex --host fixture` | exit 0; `LOCAL.md` symlinks removed; `two` removed from all three skill dirs; `one` still linked; `mine.md` and `note` untouched |
| T-0208 | REQ-OVL-005 | overlay with `AGENTS.md` and `skills/one/SKILL.md`; real file at `home/.claude/skills/one`, foreign symlink `home/.claude/LOCAL.md` → `home/elsewhere.md` | `setup link claude --host fixture` | exit 0; `one.bak` holds the real file, `one` is the overlay link; `LOCAL.md` is the overlay link, `home/elsewhere.md` unchanged, no `LOCAL.md.bak` |
| T-0209 | REQ-OVL-006 | overlay present; fresh `home`; snapshot; after the real link, remove `AGENTS.md` and one skill | `setup link opencode,claude,codex --host fixture --dry-run`; then real link twice; then dry-run after the removals | dry runs exit 0 with `Would link` / `Would remove` lines naming the custom paths, `assert_unchanged` each time; second real link exit 0, `assert_unchanged` |
| T-0210 | REQ-OVL-007 | overlay with `AGENTS.md` `NOTE-A`; `home` rendered with `setup render --host fixture`; append `NOTE-B` to `AGENTS.md`; snapshot | `setup render --host fixture --check`; then `setup render --host fixture --dry-run`; then `setup render --host fixture` | check exit 1, masked diff contains `NOTE-B`; dry run exit 0, diff shown, `assert_unchanged`; install exit 0, `config.toml` contains `NOTE-A` and `NOTE-B` |
| T-0211 | REQ-OVL-001 | two overlays `a` (`AAA`) and `b` (`BBB`); `CUSTOM_LLM_DIR=<sb>/b` (absolute) | `render --host fixture codex --custom-dir <sb>/a`; then without the flag, same env | first has `AAA` only; second has `BBB` only |
| T-0212 | REQ-OVL-008 | overlay present; `FAKE_OLLAMA_LOG` set | `setup all --host fixture` | exit 0; opencode `LOCAL.md` link and custom skills linked as under `link`; `home/.codex` and `home/.claude` absent (default tool is opencode only) |
| T-0213 | REQ-OVL-007 | overlay `AGENTS.md` contains `${NOT_SET_ANYWHERE}` | `render --host fixture codex` | exit 0; `developer_instructions` contains the literal `${NOT_SET_ANYWHERE}`; no unset-variable error |
| T-0214 | REQ-OVL-007 | overlay `AGENTS.md` is three lines containing a double quote and a backslash; `home` rendered without overlay first | `setup render --host fixture`; then `setup render --host fixture --check` | exit 0; `config.toml` parses with `tomllib`; its `developer_instructions` equals general text + `\n\n` + the exact overlay text; check exit 0 |
| T-0215 | REQ-OVL-005 | no `AGENTS.md`; real file at `home/.claude/LOCAL.md` and foreign symlink at `home/.config/opencode/LOCAL.md` → `home/elsewhere.md` | `setup link opencode,claude --host fixture` | exit 0; both entries byte-identical to before; no `.bak` |
| T-0216 | REQ-OVL-004 | fresh `home` linked with overlay skill `one`; then add a repo shared skill named `one`; snapshot | `setup link opencode --host fixture` | exit 1, stderr `Custom skill name collision: one`; the tree is unchanged, `home/.config/opencode/skills/one` still links to the overlay skill, and no `.bak` exists |
| T-0217 | REQ-OVL-001 | a plain file written at `custom_llm` | `setup link opencode --host fixture` | exit 1, stderr `Custom overlay is not a directory: <path>`, the file's content unchanged |

## M — remembered UI selection and the `r` shortcut (T-0218…T-0230)

`repo/.ui-state` is the state file (IF-0006, MOD-0004). A pty case drives keys
as in T-0181: `Enter` opens the review screen, `Enter` runs, any key returns,
`q` quits; `Right` (`l`) cycles the Command row. The state file is read at
launch, so a case writes it before starting the pty.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0218 | REQ-UI-015 | no `HOST_PROFILE`, no `SKILL_GROUP`; write `repo/.ui-state` = `host=fixture`, `tools=claude`, `groups=web`; only `home/.claude` detected | `setup ui --print-plan`, then execute the `setup` line | every line carries `--host fixture`; `setup`/`full` name `claude` and carry `--group web`; the executed line links claude's `web` members; `--print-plan` leaves the tree unchanged |
| T-0219 | REQ-UI-015 | state `host=fixture`, `tools=claude`, `groups=web`; then `HOST_PROFILE=other`, `SKILL_GROUP=core`; then flags `--host fixture --group nas` | `setup ui --print-plan` in each | state alone: fixture / claude / web; with env: `--host other` and `--group core` (env beats state, tools still `claude`); with flags: `--host fixture` and `--group nas` (flag beats env); `--print-plan` writes nothing in every run |
| T-0220 | REQ-UI-016 | state with a line with no `=`, `unknown=web`, `host=`, `host=ghost`, `tools=opencode,ghosttool`, `groups=ghostgroup`, `groups=all,core` | `setup ui --print-plan`; then with `--host nope` added | first: exit 0, plan equals a sandbox with no state file (host `none`, detection tools, `--group core`), tree unchanged, nothing on stderr; second: exit 1 naming `nope` (a flag seed is still fatal) |
| T-0221 | REQ-UI-016 | state `host=fixture`, `tools=opencode,opencode`, `groups=web,ghost`; a second sandbox with `tools=codex,opencode`, `groups=all` | `setup ui --print-plan` in each | first: `--host fixture`, tools `opencode` alone (duplicate collapsed), `--group core` (bad group field ignored, tools kept); second: tools `opencode,codex` (`UI_TOOLS` order), no `--group` (`all` valid) |
| T-0222 | REQ-UI-017 | pty; `setup ui --host fixture --group web`; only `home/.claude` detected; no state file | keys Enter, Enter, any key, q | exit 0; link effect present; `repo/.ui-state` is exactly `host=fixture`, `tools=claude`, `groups=web` (three lines, `key=value`) |
| T-0223 | REQ-UI-017 | pty; `setup ui --dry-run --host fixture`; snapshot | keys Enter, Enter, any key, q | exit 0; `repo/.ui-state` absent; `assert_unchanged` |
| T-0224 | REQ-UI-017 | pty; `setup render --host fixture` first, then `HOST_PROFILE=fixture` with the UI; snapshot | keys Right, Enter, Enter, any key, q (mode `check`, clean tree) | exit 0; the check line exits 0; `repo/.ui-state` absent; `assert_unchanged` |
| T-0225 | REQ-UI-017 | pty; `setup ui --host fixture`; remove `repo/scripts/render-configs.py`; second sandbox: `setup ui` and key q only | keys Enter, Enter, any key, q / q | first: the child exits 1, UI exit 0, `repo/.ui-state` absent; second: quit writes no state file |
| T-0226 | REQ-UI-018 | pty; `repo/.ui-state` is a directory; second sandbox: `repo/.ui-state` is a symlink to `sb/elsewhere.txt` with content `keep`; third (non-root only): `repo` is mode 0555 so creating `.ui-state` fails; `setup ui --host fixture`, Enter, Enter, any key, q | same keys in all | UI exit 0, the success result line shows, the link effect is present; first: the directory is still there; second: `sb/elsewhere.txt` still reads `keep`; third: `.ui-state` absent and no `Permission denied` in the terminal output |
| T-0227 | REQ-UI-015, REQ-017 | pty; state `host=none`, `tools=claude`, `groups=web`; `setup ui --host fixture` | keys Right, Enter, Enter, any key, q (mode `render`) | exit 0; `repo/.ui-state` is `host=fixture`, `tools=claude`, `groups=web` — host replaced, the two unused fields kept byte for byte |
| T-0228 | REQ-UI-019 | state `host=fixture`, `tools=opencode`, `groups=all`; add group `extra` to the sandbox copy of `setup.sh` plus `repo/skills/extra/demo/SKILL.md`; second sandbox pty with only `home/.claude` detected, key burst to checking every group box on the default `core` selection | `setup ui --print-plan` before and after adding the group; execute the `setup` line after; pty `setup ui --host fixture`, Enter, Enter, any key, q | no line carries `--group` in either dump; the run links `demo` into the opencode skills; the state is unchanged by the plan and direct run; the pty run writes `host=fixture`, `tools=claude`, `groups=all` |
| T-0229 | REQ-UI-017 | pty with `FAKE_OLLAMA_LOG` set; default fakes, no state; `setup ui --host fixture` in mode `pull`; second sandbox the same in mode `full` | keys to the mode, Enter, Enter, any key, q | both exit 0 with the fake ollama called; `pull` writes `host=fixture` alone; `full` writes `host=fixture`, `tools=opencode`, `groups=core` |
| T-0230 | REQ-UI-020 | pty; `setup ui --host fixture --group web`; only `home/.claude` detected; keys: `j` then `r`, then `r` then Enter, then any key and `q` | pty keys | exit 0; after the first step the review screen shows the command naming `fixture` and `claude`; the second `r` on review is ignored and the Enter runs; the result line shows; `repo/.ui-state` records `host=fixture`, `tools=claude`, `groups=web` |

## N — overlay host profiles, `list-hosts`, and picker hosts (T-0231…T-0244)

Overlay host profiles live at `<sb>/custom_llm/hosts/<name>.jsonc` unless a
case sets `CUSTOM_LLM_DIR`; repo profiles at `<sb>/repo/hosts/`. A pty case
drives keys as in T-0181. `list-hosts` lines are `<origin>  <spec>` (two
spaces).

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0231 | REQ-OVL-009 | overlay host `custom_llm/hosts/fixture.jsonc` whose `opencode.provider` is `overlay-probe`, distinct from the repo `fixture` | `setup render --host fixture`; `setup render --host fixture --check`; `setup render --host <sb>/custom_llm/hosts/fixture.jsonc` | first: exit 0, opencode config names the repo `fixture` provider, marker label `hosts/fixture.jsonc`, check exit 0; absolute-path run exit 0, config names `overlay-probe`, marker label the absolute `<sb>/custom_llm/hosts/fixture.jsonc` |
| T-0232 | REQ-OVL-009 | overlay host `solo.jsonc`; fresh `home` | `setup render --host solo`; then `setup render --host <sb>/custom_llm/hosts/solo.jsonc --check` | first exit 0, config carries the overlay provider, marker label is the absolute `<sb>/custom_llm/hosts/solo.jsonc`; check exits 0 (the same file selected by name or path renders identically) |
| T-0233 | REQ-OVL-009 | overlay hosts `solo.jsonc`; snapshot | `setup render --host solo`; then `--host ghost`; then `--host hosts/solo.jsonc`; then `--host /no/such/profile.jsonc` | solo exit 0; `ghost` exit 1, stderr contains `Unknown host: ghost (` and names `<sb>/custom_llm/hosts/ghost.jsonc` and `<sb>/repo/hosts/ghost.jsonc`; `hosts/solo.jsonc` exit 1 with `host spec must be a bare name or an absolute path`; `/no/such/profile.jsonc` exit 1 `Unknown host:` naming that path; failed runs write nothing |
| T-0234 | REQ-OVL-009 | overlay host `solo.jsonc` with `"pull": ["m-overlay"]` and a repo host of the same shape; `FAKE_OLLAMA_LOG` set | `setup pull --host solo` with a fake `ollama` | exit 0; fake log has `pull m-overlay`; stdout names `<sb>/custom_llm/hosts/solo.jsonc`; `--dry-run` prints `Would pull: m-overlay` and writes nothing |
| T-0235 | REQ-OVL-010 | repo `fixture.jsonc`, `other.jsonc`; overlay `fixture.jsonc` and `solo.jsonc`; snapshot; second sandbox with no overlay | `setup list-hosts` in each; also `setup list-hosts --host ghost --group web --dry-run` | first: exit 0, stdout exactly `custom_llm  <sb>/custom_llm/hosts/fixture.jsonc`, `repo  fixture`, `repo  other`, `custom_llm  solo` in that order; second: `repo  fixture`, `repo  other`; the flag run equals the bare `list-hosts` output; tree unchanged in all |
| T-0236 | REQ-OVL-011 | overlay host `solo.jsonc`; render `--host solo`; record target text; then render `--host <sb>/custom_llm/hosts/solo.jsonc` and compare | install by spec, then `--check` across specs; then hostless `setup render`; then `setup render --host <sb>/custom_llm/hosts/solo.jsonc` | targets byte-identical for bare name and absolute path; `--check` exit 0 across them; hostless render exit 2, stderr names `<sb>/custom_llm/hosts/solo.jsonc` and contains `--host <sb>/custom_llm/hosts/solo.jsonc`; the hinted run exits 0 and reinstalls the same text; no write on the exit-2 run |
| T-0237 | REQ-OVL-012 | overlay `custom_llm/hosts/fixture.jsonc` with the same name as repo `fixture.jsonc` names model `overlay-model-x`; the repo `fixture.jsonc` names the fixture model; an agent mirror naming `overlay-model-x` and another naming the repo fixture model | `setup sync audit`; then remove the overlay `hosts/` dir and run again | first exit 1, both model IDs flagged as host model IDs (each file read by its absolute path); second exit 1 with only the repo model ID flagged and the overlay-only mirror passing |
| T-0238 | REQ-UI-021, REQ-UI-022, REQ-UI-003 | overlay hosts `fixture.jsonc` (same name) and `solo.jsonc`; repo `fixture`, `other` | `setup ui --host fixture --print-plan`; then `setup ui --host <sb>/custom_llm/hosts/fixture.jsonc --print-plan`; then `setup ui --host solo --print-plan` | first carries `--host fixture`, and the `setup` line executed renders the repo copy (repo provider); second carries `--host <sb>/custom_llm/hosts/fixture.jsonc` and executed renders the overlay copy; third carries `--host solo`; `--print-plan` writes nothing |
| T-0239 | REQ-UI-021 | T-0238 fixture, pty window 100x40, `HOST_PROFILE=fixture` | `setup ui`, capture the Host row, `j` to the Host row then `h` once (the overlay row is printed first), capture again, then `q` | exit 0; first frame Host value is `fixture`; after `j`, `h` it is `fixture (custom)`; tree unchanged |
| T-0240 | REQ-UI-022, REQ-UI-003 | a profile at `<sb>/extra.jsonc` (not under any `hosts/`); fresh `home` | `setup ui --host <sb>/extra.jsonc --print-plan`; execute the `setup` line; then repeat in a pty and read the Host row | plan lines carry `--host <sb>/extra.jsonc`; execution links using that profile; the Host row label is `extra (path)`; exit 0 |
| T-0241 | REQ-UI-022 | repo-only host `other`; fresh `home` | `setup ui --host <sb>/repo/hosts/other.jsonc --print-plan`; execute the `setup` line | plan carries `--host <sb>/repo/hosts/other.jsonc`; execution renders the repo `other` provider; exit 0 |
| T-0242 | REQ-UI-023 | pty; overlay has same-name `fixture`; no state file; only `home/.claude` detected | `setup ui --host fixture`, keys Enter, Enter, any key, q; second sandbox: state `host=<sb>/repo/hosts/fixture.jsonc`, `setup ui --print-plan` | first writes `repo/.ui-state` `host=fixture` (three lines: host, tools, groups); second prints `--host <sb>/repo/hosts/fixture.jsonc` and leaves the tree unchanged |
| T-0243 | REQ-UI-022 | fresh `home`; snapshot | `setup ui --host hosts/fixture.jsonc --print-plan`; then `setup ui --host /no/such.jsonc --print-plan`; then `setup ui --host solo --print-plan` with overlay hosts `solo.jsonc` | first and second exit 1 with `Unknown host: <spec>`; third exit 0 with `--host solo`; tree unchanged |
| T-0244 | REQ-UI-021, REQ-UI-005 | sandbox whose `repo/setup.sh` is a shim failing `list-hosts` with exit 3 (copying the real script beside it); second sandbox whose shim prints a `bad row` line for `list-hosts` | `setup ui --print-plan` in each | exit 2; stderr has the shim's text plus `list-hosts failed; cannot build the host table` / `Unexpected list-hosts row: bad row`; tree unchanged |
| T-0245 | REQ-OVL-009 | overlay hosts `solo.jsonc`; repo `fixture.jsonc`, `other.jsonc`; fresh `home` | `python3 scripts/render-configs.py --host solo codex`; then `--host <sb>/repo/hosts/other.jsonc codex`; then `--host hosts/solo.jsonc codex`; then `--host /no/such.jsonc codex` | solo exit 0 with the overlay provider; absolute repo path exit 0 with the `other` provider; relative exit 2, stderr contains `host spec must be a bare name or an absolute path`; missing absolute exit 2, stderr contains `no such host profile` and the path; failed runs write nothing |
| T-0246 | REQ-OVL-009 | overlay host `solo.jsonc` with pull `m-overlay`; repo `other.jsonc` extended with `"pull": ["other-model:latest"]`; `FAKE_OLLAMA_LOG` set; fresh `home` | `setup link opencode --host solo`; `HOST_PROFILE=solo setup link claude`; `setup all --host <sb>/repo/hosts/other.jsonc` | first and second exit 0, each tool's config carries the overlay provider (`HOST_PROFILE` selects the overlay copy); third exit 0, fake ollama log has `pull` of `other`'s model, opencode config carries the `other` provider |
| T-0247 | REQ-OVL-010 | overlay at `<sb>/alt-overlay` with `hosts/solo.jsonc`, `CUSTOM_LLM_DIR=<sb>/alt-overlay`; a repo dir named `hosts/dir.jsonc`; second sandbox: `CUSTOM_LLM_DIR` is a plain file; third: repo `hosts/none.jsonc` | `setup list-hosts` in each | first lists `custom_llm  solo` from the alt overlay and skips `dir.jsonc`; second prints only the repo rows, exit 0; third prints `repo  <sb>/repo/hosts/none.jsonc`; tree unchanged in all |
| T-0248 | REQ-OVL-012 | `custom_llm/hosts/bad.jsonc` invalid JSON; repo fixture profiles valid | `setup sync audit`; then remove the overlay `hosts/` dir and run again | first exit 2 naming `<sb>/custom_llm/hosts/bad.jsonc`; second exit 0 |
| T-0249 | REQ-UI-023, REQ-UI-022 | an existing regular `<sb>/a+b.jsonc`; state `host=<sb>/a+b.jsonc`; second sandbox no state | `setup ui --print-plan`; then `setup ui --host <sb>/a+b.jsonc --print-plan` | first exit 0, plan equals the no-state plan (field ignored), nothing on stderr; second exit 1 `Unknown host: <sb>/a+b.jsonc`; tree unchanged in both |

## O — custom skills in the picker (T-0250…T-0252)

Overlay skills are directories under `<sb>/custom_llm/skills/`. `list-custom-skills`
prints one `<name>` per line. A pty case drives keys as in T-0181.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0250 | REQ-OVL-013 | overlay skills `one`, `two`; hidden `.hidden/` and plain file `note.txt`; snapshot; second sandbox with no overlay; third with `CUSTOM_LLM_DIR` at an overlay holding `solo/` | `setup list-custom-skills` in each; also `setup list-custom-skills --host ghost --group web` in the first | first: exit 0, stdout exactly `one`, `two` (one per line), the flag run equals the bare output, tree unchanged; second: exit 0, empty stdout, tree unchanged; third: stdout `solo` |
| T-0251 | REQ-UI-024 | pty window 100x40, `TERM=xterm`, UTF-8 locale; overlay skill `one`; snapshot; second sandbox with no overlay skills | `setup ui`, then `q` in each | first exit 0; the screen shows `custom (custom_llm)` between the `Groups` header and `Run`; the row is not a checkbox or cursor row; tree unchanged; second screen has no `custom (custom_llm)` row |
| T-0252 | REQ-UI-024 | sandbox whose `repo/setup.sh` is a shim failing `list-custom-skills` with exit 3 (real script copied beside it); snapshot | `setup ui --print-plan` | exit 2; stderr has the shim's text plus `list-custom-skills failed; cannot build the custom skill table`; tree unchanged |

## P — host-profile overrides (T-0253…T-0272)

A profile may set any key of `opencode`, `claude`, and `codex` (IF-0002b).
Each case writes `hosts/<name>.jsonc` in the sandbox; `repo/codex/config.toml`,
`repo/opencode/opencode.jsonc`, and `repo/claude/settings.json` are the general
sources and may be edited in the sandbox for a case. The composed target is
asserted by parsing it (`tomllib` / JSON) and checking the key path, plus the
exact text where the case is about text (comments, line order, marker).

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0253 | REQ-HOV-002 | profile: `opencode.autoupdate = true`, `opencode.compaction.reserved = 5000`, `claude.theme = "light"`, `claude.env.ANTHROPIC_BASE_URL = "http://x"`; fresh `home` | `setup render --host p`; then `--check` | exit 0; opencode target has `autoupdate: true`, `compaction.reserved: 5000`, keeps `compaction.auto`/`prune` and `permission`; claude target has `theme: "light"`, `env` keeps `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` and gains the new URL; second run `--check` exit 0 |
| T-0254 | REQ-HOV-002 | profile: `opencode.instructions = ["~/x.md"]`, `claude.permissions.deny = ["Bash(rm -rf *)"]` | `setup render --host p` | opencode `instructions` is exactly `["~/x.md"]`; claude `permissions.deny` is exactly the one entry and `permissions.allow` is the general list; no element of the general array survives in the replaced one |
| T-0255 | REQ-HOV-003, REQ-HOV-005 | profile A: `opencode.policies = null`; profile B: `claude.theme = NaN` (raw text, not JSONC comment); profile C: `claude.x = Infinity`; profile D: `claude.env.X = "\ud800"`; snapshot | `setup render --host A`; `--host B`; `--host C`; `--host D` | each exit 2 naming the key path (`opencode.policies`, `claude.theme`, `claude.x`, `claude.env.X`); nothing written; tree unchanged |
| T-0256 | REQ-HOV-003 | profile: `claude.sandbox = "off"` (general `sandbox` is an object); second profile: `codex.history = "off"` (general has `[history]`) | `setup render --host s claude`; `setup render --host h codex` | each exit 2 naming the key path and `claude/settings.json` / `codex/config.toml`; nothing written |
| T-0257 | REQ-HOV-004 | general `codex/config.toml` edited to add a trailing `# keep` comment on the `sandbox_mode` line; profile: `codex.approval_policy = "never"`, `codex.sandbox_mode = "danger-full-access"` | `setup render --host p codex` | codex target parses; `approval_policy` is `never`, `sandbox_mode` is `danger-full-access`; each old value is gone; the comment lines above them and the trailing `# keep` on the rewritten line are unchanged; every other line of the general file is unchanged |
| T-0258 | REQ-HOV-004 | profile: `codex.features.new_flag = true`, `codex.agents.max_depth = 5` | `setup render --host p codex` | codex target parses; `features.new_flag` is `true` and appears in the `[features]` block after its existing keys; `agents.max_depth` is `5`, `agents.max_threads` stays `6`; no `new_flag` line exists outside `[features]` |
| T-0259 | REQ-HOV-004 | profile: `codex.sandbox_workspace_write.network_access = true` | `setup render --host p codex` | parses; `sandbox_workspace_write.network_access` is `true`; `exclude_slash_tmp` stays `false`; the `# No outbound network…` comment line stays; the `[sandbox_workspace_write]` header appears once |
| T-0260 | REQ-HOV-004 | profile: `codex.tools.web_search = true`, `codex.mcp_servers.extra = {"command": "x", "args": ["a"], "enabled": true}`, plus `codex.model = "m"` | `setup render --host p codex` | parses; `tools.web_search` is `true`; `mcp_servers.extra.command` is `x`, `args` is `["a"]`, `enabled` is `true`; existing `mcp_servers.omx_state` untouched; the `@@HOST_SCALARS@@` line is absent; each emitted `[table]` header precedes only its own keys; `model = "m"` sits above all table headers |
| T-0261 | REQ-HOV-006 | profile: `codex.projects = {"/home/shaowu": {"trust_level": "untrusted"}}` | `setup render --host p codex` | parses; `projects["/home/shaowu"].trust_level` is `untrusted`; the `[projects."/home/shaowu"]` header appears once; the other two `[projects.…]` blocks are unchanged |
| T-0262 | REQ-HOV-006 | general `codex/config.toml` edited to set `history = "keep"` on a line (no `[history]` table); profile `codex.history = "off"` | `setup render --host p codex` | parses; `history` is `off`; the single assignment is rewritten, not duplicated |
| T-0263 | REQ-HOV-006 | first: general `codex/config.toml` edited to `sandbox = { enabled = true }` (inline table); profile `codex.sandbox.enabled = false`. Second: general edited to add `a.b = 1` at top level; profile `codex.a.c = 2` | `setup render --host p codex` in each; then a third run with `codex.a.b = 9` on the second sandbox | first and second exit 2 naming `codex.sandbox.enabled` and `codex.a.c` and the text `keep this key as its own single-line assignment or a [table] header in codex/config.toml`, no target written; third exits 0 with `a.b` rewritten to `9` |
| T-0264 | REQ-HOV-005 | profile A: `codex.notify = [{"a": 1}]`; profile B: `codex.notify = [["a"]]`; profile C: `codex.limit = 0.5` with `codex.bad = NaN` raw | `setup render --host A codex`; `--host B codex`; `--host C codex` | A, B, C exit 2 naming `codex.notify`, `codex.notify`, `codex.bad`; nothing written |
| T-0265 | REQ-HOV-007 | profile `codex.developer_instructions = "HOST TEXT"`; overlay `AGENTS.md` = `OVERLAY TEXT`; second sandbox without overlay | `setup render --host p codex` in each; then `--check` in the first | first: `developer_instructions` is `"HOST TEXT\n\nOVERLAY TEXT"`; second: `"HOST TEXT"`; the assignment appears once; `--check` exit 0 |
| T-0266 | REQ-HOV-008 | profile with a codex key and a claude key; fresh `home`; second sandbox with a pre-installed generated codex target chmod-ed `644` | `setup render --host p`; `stat -c %a` on each target; in the second sandbox re-render the same profile | first: all three targets `600`; second: unchanged text, mode becomes `600` |
| T-0267 | REQ-HOV-009 | untouched sandbox; profile `fixture`; second sandbox with codex rendered from `hosts/opencode.jsonc` (no `codex` section) | `setup render --host fixture codex`; compare against the recorded previous-renderer baseline; then `--check`; in the second sandbox `setup render --host opencode codex` | fixture target byte-identical to its baseline, `--check` exit 0; second target has the `# no host profile: Codex uses its own default provider and model` line at the marker, byte-identical to the previous renderer |
| T-0268 | REQ-HOV-009 | profile with only `codex.sandbox_mode = "read-only"`; second sandbox, no host | `setup render --host p codex`; then hostless `setup render codex` in the second | first: target contains no `@@HOST_SCALARS@@` and no `no host profile` note, `sandbox_mode` is `read-only`; second: target contains `# no host profile: Codex uses its own default provider and model` |
| T-0269 | REQ-HOV-008 | profile: `codex.model_providers.x.http_headers.Authorization = "Bearer sk-test-SECRET1"`, `codex.mcp_servers.y.args = ["--api-key", "sk-test-SECRET2"]`, `codex.mcp_servers.y.env.AWS_ACCESS_KEY_ID = "AKIAEXAMPLE"`, `codex.api_keys = ["plain-array-secret"]`, `codex.mcp_servers.z.env.Cookie = "session=SECRET3"`, `codex.mcp_servers.z.args = ["--token", "ghp_SECRET4"]`, `codex.other = "xoxb-SECRET5"`; general `codex/config.toml` carries a single-quoted `a = 'Bearer sk-test-SECRET6'` line and the profile sets a value elsewhere; fresh `home` | `setup render --host p --dry-run`; then `setup render --host p` | stdout contains none of `SECRET1`…`SECRET6`, `AKIAEXAMPLE`, `plain-array-secret`, `session=SECRET3`; installed codex target contains the real values |
| T-0270 | REQ-HOV-010 | general `codex/config.toml` edited so a bare key `extra = 1` sits between the marker and the first `[table]` header; profile `codex.tools.web_search = true` (a new table) | `setup render --host p codex` | exit 2 naming the `@@HOST_SCALARS@@` marker and telling to move it above the first table header; no target written |
| T-0271 | REQ-HOV-011 | profile: `codex.mcp_servers.extra.env.TOKEN = "${TEST_TOKEN}"`; snapshot | `setup render --host p codex` with `TEST_TOKEN` unset, then set to `abc` | unset: exit 2 naming `hosts/p.jsonc`, `codex.mcp_servers.extra.env.TOKEN`, and `TEST_TOKEN`; nothing written. set: parses, `mcp_servers.extra.env.TOKEN` is `abc` |
| T-0272 | REQ-HOV-005 | profile: `codex.temperature = 0.7`, `codex.notify = ["x", "y"]`, `codex.limit = 1048576`; second profile `codex.big = 1000000000000000000000000000000` | `setup render --host p codex`; then the second | first parses; `temperature` is `0.7` (float), `notify` is `["x", "y"]`, `limit` is `1048576`; second exits 2 naming `codex.big`, nothing written |

## Q — shared agent rules (T-0273…T-0285)

`RULE.md` at the repo root holds named blocks, each an `Agents:` list and a rule
text, and each agent body ends with the `## Shared rules` section holding the
blocks that name it (IF-0003a). Each case runs in the sandbox; `repo/RULE.md`
and `repo/opencode/agents/<name>.md` may be edited in the sandbox. "Clean"
means the checked-in tree after `sync rules apply --all` has been run.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0273 | REQ-RULE-003, REQ-RULE-005 | clean tree | `sync audit` | exit 0; every source and mirror `ok`; no `shared rule` finding |
| T-0274 | REQ-RULE-005 | edit one character inside `code-reviewer`'s `## Shared rules` section in `repo/opencode/agents/code-reviewer.md` | `sync audit`; `sync check --all` | `audit` exit 1 with `shared rule: section differs from RULE.md (blocks: ` naming `code-reviewer` and its block names; `check` exit 1; other agents `ok` |
| T-0275 | REQ-RULE-005 | state A: delete the `## Shared rules` section from `repo/opencode/agents/tester.md`; state B: delete the section from `repo/claude/agents/tester.md` only | `sync audit` in each | each exit 1 with `shared rule: missing section` on the `tester` line for the affected file; the other file unchanged |
| T-0276 | REQ-RULE-002 | add `repo/opencode/agents/extra.md` with a valid frontmatter and body; then add `extra` to an `Agents:` line in `repo/RULE.md` | `sync audit`; `sync rules apply --all`; then, with `extra` listed, `sync rules apply extra`, `sync rules apply --all`, and `sync audit` | first: `audit` exit 1 `shared rule: missing section` for `extra` and `rules apply --all` exit 2 naming `extra`; second: apply exits 0, `extra`'s section appears, the full apply exits 0, audit exit 0 |
| T-0277 | REQ-RULE-001, REQ-RULE-002 | `repo/RULE.md` `Agents:` lists `ghost` with no file; snapshot | `sync audit`; `sync rules apply --all` | each exit 2 naming `ghost`; nothing written |
| T-0278 | REQ-RULE-001 | state A: a `## X` block with no `Agents:` line; state B: a block whose text is blank; state C: `Agents: Code_Reviewer`; state D: `code-reviewer, code-reviewer`; state E: a block naming one agent; snapshot | `sync rules apply --all` in each | each exit 2 naming `RULE.md:<line>` and the reason (state E naming the block); tree unchanged |
| T-0279 | REQ-RULE-004 | append `- Never invent a finding.` to the `Review` block text in `repo/RULE.md` | `sync rules apply --all`; then `sync audit` | exit 0; the section of every agent in that block ends with the new text, a second block in the same section keeps its text and order, the source and mirrors of each named agent carry it, an agent outside the block is byte-identical, audit exit 0 |
| T-0280 | REQ-RULE-004 | clean tree | `sync rules apply --all`; then `sync rules apply --all` again | each exit 0; no file's content or mode changes; no mirror is created for `build`, `plan`, `design` |
| T-0281 | REQ-RULE-004 | edit one rule line in `repo/RULE.md`; snapshot | `sync rules apply --dry-run --all` | exit 0; unified diff printed per affected source and mirror; tree byte-identical |
| T-0282 | REQ-RULE-004 | clean tree | `sync rules apply`; `sync rules apply nosuchagent`; `sync rules apply --all build`; `sync rules apply --all --tool claude` after editing a rule | first three exit 2 with nothing written; the last exits 0, updates sources and `claude` mirrors, leaves every `codex` mirror byte-identical |
| T-0283 | REQ-RULE-003, REQ-RULE-005 | move `## Shared rules` in `repo/opencode/agents/challenger.md` above its `## Guardrails` section; then add a second `## Shared rules` section at the end | `sync audit`; then `sync rules apply --all`; then `sync audit` | first audit exits 1 `section differs`; apply exit 0; final audit exit 0; one heading remains, last, and `## Guardrails` is intact |
| T-0284 | REQ-RULE-006 | clean tree | `bash setup.sh --dry-run sync rules apply --all`; `bash setup.sh sync --dry-run rules apply --all`; `bash setup.sh sync rules apply --all` | the dry runs exit 0 and print the same diff with the tree unchanged; the plain run exits 0 and applies |
| T-0285 | REQ-RULE-004 | clean tree; edit `repo/RULE.md` so a rule changes; make one codex mirror unable to round-trip (the `tester` source body made to contain `"""`); snapshot | `sync rules apply --all` | exit 2 naming the file that failed to compose; every source and mirror byte-identical (nothing written before all texts validate) |

## R — shared skill tree and index (T-0286, T-0287)

The shared skills live under `skills/<group>/<name>/SKILL.md` and are indexed in
`SKILL-LIST.md` under `## Skills`. Each case reads the sandbox copy of those
files; no command runs.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0286 | skill frontmatter rules | clean tree | `unittest tests.test_skills` | every skill directory holds a `SKILL.md`; `name` equals the directory name, lowercase letters/digits/hyphens, at most 64 characters; `description` is non-empty, at most 1024 characters, and has no `<` |
| T-0287 | SKILL-LIST.md index | clean tree; then one Skills row renamed in `repo/SKILL-LIST.md` | `unittest tests.test_skills` | clean tree passes; the renamed copy fails naming the drift; each row's group matches its folder |

## S — agent events, monitor, and hook scripts (T-0290…T-0308)

`scripts/agent-events.py` (MOD-0005, MOD-0006) and the installed hook wiring.
Each case sets `XDG_STATE_HOME`, `XDG_CONFIG_HOME`, and `HOME` inside the
sandbox (T-0307 excepted), feeds a recorded native payload on stdin to
`python3 scripts/agent-events.py emit …`, and inspects the state directory.
Design: `requirements/features/agent-events.md`; contracts IF-0007, IF-0008,
IF-0009.

| ID | REQ | Arrange | Run | Expect |
| --- | --- | --- | --- | --- |
| T-0290 | REQ-EVT-001, REQ-EVT-002 | Claude `Stop` payload `{"session_id":"s1","cwd":"/work/p","hook_event_name":"Stop"}` | `emit --tool claude --event Stop` | exit 0, no stdout/stderr; one record in `<state>/claude-s1.jsonl` with `v:1`, integer `ts`, `tool:"claude"`, `event:"agent.stop"`, `session_id:"s1"`, `parent_id:null`, `cwd:"/work/p"`, `title:null`, `data:{"outcome":"ok"}` |
| T-0291 | REQ-EVT-001 | state A: Claude `PreToolUse` with `tool_name:"AskUserQuestion"`, `tool_input.questions:[{header:"Scope",question:"Which?",options:[{label:"a",description:"x"}, "b"]}]`; state B: `PreToolUse` with `tool_name:"Bash"` | `emit --tool claude --event PreToolUse` in each | A: one `agent.ask` record with `data.questions == [{"header":"Scope","question":"Which?","options":["a","b"]}]`; B: exit 0, no output, no file, state dir unchanged |
| T-0292 | REQ-EVT-001 | Codex `Stop`; `PreToolUse` `tool_name:"request_user_input"` with `tool_input.questions`; `PreToolUse` `tool_name:"Bash"`; `PermissionRequest` `tool_name:"Bash"`; `PostToolUse` `tool_name:"Bash"` | `emit --tool codex --event …` per payload | `Stop` → `agent.stop` ok; `request_user_input` → `agent.ask`; `Bash` PreToolUse → no write; `PermissionRequest` → `permission.ask` `data.tool:"Bash"`; `PostToolUse` → `turn.resume` with `data {}` |
| T-0293 | REQ-EVT-001 | OpenCode canonical payloads for `agent.ask`, `agent.stop` failed/interrupted, `permission.ask`, `turn.resume`, `session.start`, `session.end`, `turn.start`; Claude `StopFailure`, `Interrupt`, `SessionStart` with `source` `startup`, `compact`, `clear` | `emit` per payload | each maps to the canonical record with the stated `data`; `StopFailure` `failed`, `Interrupt` `interrupted`; `SessionStart` `startup` → `session.start`, `compact` and `clear` → exit 0, no write |
| T-0294 | REQ-EVT-002 | `agent.ask` with 12 questions, one with 12 options, a 250-char question, an option object with no `label`, and a payload whose encoded line would exceed 8192 bytes; then `agent.stop` with `data` absent and with `data.outcome:"bogus"`; then `turn.start` with `data` absent | `emit --tool opencode --event …` | 10 questions, 10 options, 200-char string, `""` for label-less option; encoded line ≤ 8192 bytes with trailing questions dropped; both `agent.stop` give `data.outcome:"ok"`; `turn.start` gives `data:{}` |
| T-0295 | REQ-EVT-003 | `session_id` `"../../x y/z"`, a 150-character id, `""`, and absent | `emit --tool claude --event Stop` per payload | files `claude-.._.._x_y_z.jsonl`, `claude-<first 100 chars>.jsonl`, `claude-unknown.jsonl`, `claude-unknown.jsonl`; nothing written outside the state dir; state dir mode 0700 when created |
| T-0296 | REQ-EVT-004 | two emits to the same session; then append `{"broken"` to the file | `monitor` | one file with two valid records then the partial line; the row reflects the second record's state |
| T-0297 | REQ-EVT-005, REQ-EVT-007 | state A: stdin `not json`; state B: stdin `[1,2]`; state C: state dir read-only containing an 8-day-old `old.jsonl` and `s9.jsonl`; state D: `config.json` `{bad json`; state E: empty stdin with `--event Stop` | each `emit` | each exit 0, stdout and stderr empty; A/B/C write no record; C leaves `old.jsonl` in place (no prune); D still writes the record and runs no script; E writes `claude-unknown.jsonl` with `agent.stop` `ok` (empty stdin is `{}`) |
| T-0298 | REQ-EVT-006 | none | `emit --tool nope --event Stop`; `emit --tool claude`; `emit`; `bogus`; `monitor --bogus`; `--help` | first five exit 2 with a message on stderr and nothing written; `--help` exits 0 with usage on stdout |
| T-0299 | REQ-EVT-007 | state files with mtime 8 days ago (`old.jsonl`), 6 days ago (`new.jsonl`), and an 8-day `notes.txt` | `emit --tool claude --event Stop` | `old.jsonl` removed; `new.jsonl` and `notes.txt` present; the new record file present |
| T-0300 | REQ-EVT-008, REQ-EVT-005 | `config.json`: `agent.stop` → script 1 (logs argv, cwd, stdin, env; exits 7), script 2 (sleeps 5 s, `timeout_s: 1`), script 3 (echoes to stdout and stderr; exits 0); then `total_timeout_s: 1` with two 5 s scripts and `timeout_s: 5`; then entries with `timeout_s: 0`, `timeout_s: 61`, and no `cmd`; then `total_timeout_s: 0` | `emit --tool claude --event Stop` per config | first: log shows scripts 1, 2, 3 in order; script 2 killed near 1 s; stdin equals the record line; env has `AGENT_EVENTS_TOOL=claude`, `AGENT_EVENTS_EVENT=agent.stop`, `AGENT_EVENTS_SESSION=s1` raw; cwd is the state dir; emit stdout and stderr empty; second: total phase ends near 1 s, second script killed or not started; third: invalid entries skipped, valid sibling runs; fourth: no script runs; all exit 0 |
| T-0301 | REQ-EVT-009 | one record per session for each event/outcome; plus `WORKING` aged 870 s and 930 s; `NEEDS-ANSWER` and `NEEDS-APPROVAL` aged 2000 s | `monitor` | states `NEEDS-APPROVAL`, `NEEDS-ANSWER`, `WORKING` (start, resume), `FAILED`, `STOPPED` (ok, interrupted), `ENDED`; 930 s `WORKING` → `STALE`, 870 s stays `WORKING`; the 2000 s needs rows stay `NEEDS-ANSWER` / `NEEDS-APPROVAL` |
| T-0302 | REQ-EVT-010 | sessions in mixed states; a 60-char `cwd`; a long question; an ask with empty questions and a `title`; one with neither | `monitor`; `monitor --json` | header and columns padded to widths 14/8/8/5/40/40 with two-space gaps; order per IF-0007; `SESSION` 8 chars; `AGE` matches `^[0-9]+[smhd]$`; `DIR` left-truncated to 40 incl `…`; `TITLE` right-truncated to 40 incl `…`, `-` fallback; JSON array carries the nine IF-0007 fields with `null` for missing strings; exit 0 |
| T-0303 | REQ-EVT-011 | state dir absent; then empty | `monitor`; `monitor --json` in each | `no sessions` and `[]`; exit 0; nothing created |
| T-0304 | REQ-EVT-012, REQ-EVT-013 | sandbox tree | `bash setup.sh render --host fixture`; inspect `home/.claude/settings.json` and `home/.codex/config.toml` | Claude `hooks` has exactly the nine events in IF-0008 shape, `matcher` only on `PreToolUse`, no `timeout`, each command exactly the IF-0008 string; Codex has exactly the eight `[[hooks.X]]` tables with one handler table each, matcher only on `PreToolUse`; no other hook entries; render still passes the existing checks |
| T-0305 | REQ-EVT-014, REQ-EVT-015 | sandbox tree with `XDG_CONFIG_HOME` unset; then a `--dry-run` link into a fresh HOME; then a foreign regular file at `home/.config/agent-events/agent-events.py` | `bash setup.sh link opencode,claude,codex`; dry-run; link again | `~/.config/agent-events/` created and the path is a symlink to `repo/scripts/agent-events.py`; plugin linked and source names the ten OpenCode event types, the `question` filter, `session_id`, `ctx.location.directory`, `ctx.session.get`, and the spawn options; `home/.config/agent-events/config.json` not created; a foreign file follows the IF-0001a link rules; dry-run reports the symlink and writes nothing |
| T-0306 | REQ-EVT-016, REQ-EVT-012, REQ-EVT-013 | rendered commands read from T-0304's files; `python3` absent from PATH, then a fake `python3` on PATH that exits 2, then the script symlink absent | each command run through `sh -c` in the sandbox | exit 0 and empty stdout and stderr in every case; no file created |
| T-0307 | REQ-EVT-003, REQ-EVT-008 | `XDG_STATE_HOME` and `XDG_CONFIG_HOME` unset, then set to empty; config at `home/.config/agent-events/config.json` with one script | `emit --tool claude --event Stop`; inspect | record under `home/.local/state/agent-events/claude-s1.jsonl`; the script runs in both cases |
| T-0308 | REQ-EVT-001, REQ-EVT-009 | a session whose last record is `agent.ask`; then Claude `PostToolUse` → assert; reset, `permission.ask`; then Codex `PostToolUse`; then OpenCode `permission.replied`, `form.replied`, `form.cancelled` as separate sessions ending in `agent.ask` | emit the clearing signal; `monitor` after each | each clearing signal writes a `turn.resume` record and the row is `WORKING`; the earlier `NEEDS-*` state is gone |
| T-0309 | REQ-EVT-017, REQ-OVL-014 | `repo/hooks/notify.sh`, `repo/hooks/agent-events.json`, and `custom_llm/hooks/log.sh` executable files; `custom_llm/agent-events.json`; then state B: `custom_llm/hooks/notify.sh` colliding with the repo hook; then state C: no overlay json and a stale `home/.config/agent-events/config.json` symlink into the overlay; then state D: a real file at `home/.config/agent-events/config.json`; then state E: `custom_llm/hooks/agent-events.json` present | `bash setup.sh link opencode,claude,codex` in each; also `--dry-run` into a fresh HOME | A: `home/.config/agent-events/hooks/notify.sh` and `log.sh` are symlinks to the repo and overlay sources and no `.json` entry is linked into `hooks/`; `defaults.json` is a symlink to `repo/hooks/agent-events.json`; `config.json` is a symlink to `custom_llm/agent-events.json`; `~/.config/agent-events/` and `hooks/` created; B: exit 1 `Custom hook name collision: notify.sh`, nothing written; C: stale overlay config link removed, `defaults.json` link still present; D: real config file untouched; E: no collision, `custom_llm/hooks/agent-events.json` is not linked into `hooks/`; dry-run prints the `Would link` lines and writes nothing; `render` never touches the config dir |
| T-0310 | REQ-EVT-018 | `config.json` `agent.stop` → entries `["notify.sh"]` (installed in `home/.config/agent-events/hooks/notify.sh`, not on PATH), `["log.sh"]` (not installed, on PATH in `<sb>/bin`), and `["/bin/sh", "<abs script>"]`; snapshot PATH | `emit --tool claude --event Stop` | `notify.sh` runs from the hooks dir with the record on stdin; `log.sh` runs from PATH; the absolute entry runs unchanged; exit 0, emit silent |
| T-0311 | REQ-EVT-019 | sandbox `bin/notify-send` stub that logs argv and a `bin/git` stub that prints `/srv/repo/claude-worker`; `agent.ask` record with tool `claude`, cwd `/work/p/sub`, title, question; then no `bin/git` and an `agent.stop` record with tool `opencode`, cwd `/work/p`, title; then a `permission.ask` record with tool `codex`, cwd `/work/p`, `data.tool` `Bash`; then `AGENT_NOTIFY_BACKEND=none`; then stdin `not json` | `bash hooks/notify.sh` with the record on stdin in each | ask: exit 0, silent, stub log ends with `Claude Code — Needs answer — claude-worker · Add notification context Which tools?`; stop: `OpenCode — Stopped — p Add notification context`; permission: `Codex — Needs approval — p Bash: /work/p`; the override and bad stdin leave the log unchanged and exit 0, silent |
| T-0312 | REQ-EVT-020 | sandbox `home/.config/agent-events/hooks/notify.sh` and `log.sh` stubs that log argv and exit 0; `home/.config/agent-events/defaults.json` = repo `hooks/agent-events.json` content; then state B: `config.json` adding `agent.stop` → `log.sh`; state C: `config.json` is `not json`; state D: `defaults.json` is `not json` with `config.json` `agent.stop` → `log.sh`; state E: valid both, `config.json` sets `total_timeout_s: 2` and `agent.stop` → `["/bin/sleep", "5"]` then `["log.sh"]`; state F: valid both, `config.json` adds `turn.start` → `log.sh` | `emit --tool claude --event Stop` in A–E, `--event UserPromptSubmit` in F | A: exit 0, silent, only `notify.sh` ran (no `config.json` needed); B: both ran, `notify.sh` before `log.sh` in the argv log; C: only `notify.sh` ran, exit 0; D: only `log.sh` ran; E: `notify.sh` ran, the sleep was killed near 2 s, `log.sh` did not run, elapsed under 4 s; F: `log.sh` ran, `notify.sh` did not |
