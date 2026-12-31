# agent-team — test architecture design

Entry point for the design of the end-to-end test suite for `setup.sh`,
`scripts/render-configs.py`, and `scripts/sync-agents.py`.

Domain profile: **cli**. Design covers the test suite only; the tool itself is
described in `README.md` at the repo root.

## Index

| ID | Document | Status |
| --- | --- | --- |
| — | [requirements/requirements.md](requirements/requirements.md) | final |
| — | [requirements/scope.md](requirements/scope.md) | final |
| — | [requirements/flows.md](requirements/flows.md) | final |
| — | [requirements/features/custom-llm.md](requirements/features/custom-llm.md) | final |
| — | [requirements/features/host-profile-overrides.md](requirements/features/host-profile-overrides.md) | final |
| — | [requirements/features/agent-rules.md](requirements/features/agent-rules.md) | final |
| — | [requirements/features/agent-events.md](requirements/features/agent-events.md) | design |
| — | [architecture/overview.md](architecture/overview.md) | final |
| MOD-0001 | [architecture/modules/harness.md](architecture/modules/harness.md) | final |
| MOD-0002 | [architecture/modules/fakes.md](architecture/modules/fakes.md) | final |
| MOD-0003 | [architecture/modules/bash32-lint.md](architecture/modules/bash32-lint.md) | final |
| MOD-0004 | [architecture/modules/setup-ui.md](architecture/modules/setup-ui.md) | final |
| MOD-0005 | [architecture/modules/agent-events.md](architecture/modules/agent-events.md) | design |
| MOD-0006 | [architecture/modules/monitor.md](architecture/modules/monitor.md) | design |
| MOD-0007 | [architecture/modules/opencode-events.md](architecture/modules/opencode-events.md) | design |
| — | [ui/screens.md](ui/screens.md) | final |
| — | [architecture/data-model.md](architecture/data-model.md) | final |
| ADR-0001 | [architecture/decisions/ADR-0001-e2e-sandbox.md](architecture/decisions/ADR-0001-e2e-sandbox.md) | final |
| ADR-0002 | [architecture/decisions/ADR-0002-stdlib-unittest.md](architecture/decisions/ADR-0002-stdlib-unittest.md) | final |
| ADR-0003 | [architecture/decisions/ADR-0003-closed-path-fakes.md](architecture/decisions/ADR-0003-closed-path-fakes.md) | final |
| ADR-0004 | [architecture/decisions/ADR-0004-no-product-change.md](architecture/decisions/ADR-0004-no-product-change.md) | final |
| ADR-0005 | [architecture/decisions/ADR-0005-opt-in-real-verify.md](architecture/decisions/ADR-0005-opt-in-real-verify.md) | final |
| ADR-0006 | [architecture/decisions/ADR-0006-bash-tui.md](architecture/decisions/ADR-0006-bash-tui.md) | final |
| ADR-0007 | [architecture/decisions/ADR-0007-custom-overlay.md](architecture/decisions/ADR-0007-custom-overlay.md) | final |
| ADR-0008 | [architecture/decisions/ADR-0008-overlay-host-profiles.md](architecture/decisions/ADR-0008-overlay-host-profiles.md) | final |
| ADR-0009 | [architecture/decisions/ADR-0009-host-profile-overrides.md](architecture/decisions/ADR-0009-host-profile-overrides.md) | final |
| ADR-0010 | [architecture/decisions/ADR-0010-shared-agent-rules.md](architecture/decisions/ADR-0010-shared-agent-rules.md) | final |
| ADR-0011 | [architecture/decisions/ADR-0011-agent-events.md](architecture/decisions/ADR-0011-agent-events.md) | design |
| IF-0001 | [contracts/cli.md](contracts/cli.md) | final |
| IF-0005 | [contracts/cli.md](contracts/cli.md) | final |
| IF-0006 | [contracts/cli.md](contracts/cli.md) | final |
| IF-0007 | [contracts/cli.md](contracts/cli.md) | design |
| IF-0008 | [contracts/cli.md](contracts/cli.md) | design |
| IF-0009 | [contracts/schemas.md](contracts/schemas.md) | design |
| IF-0004 | [contracts/fakes.md](contracts/fakes.md) | final |
| — | [contracts/api.md](contracts/api.md) | N/A |
| — | [contracts/registers.md](contracts/registers.md) | N/A |
| — | [contracts/protocols.md](contracts/protocols.md) | N/A |
| — | [testing/TEST_PLAN.md](testing/TEST_PLAN.md) | final |
| — | [testing/cases.md](testing/cases.md) | final |
| — | [testing/trace.md](testing/trace.md) | final |
| — | [operations/build.md](operations/build.md) | final |
| — | [operations/repos.md](operations/repos.md) | final |
| — | [operations/deploy.md](operations/deploy.md) | N/A |
| — | [operations/calibration.md](operations/calibration.md) | N/A |

## Decision in one paragraph

The suite is black-box and end-to-end. Each case copies the working tree to a
temporary directory, builds a closed `PATH` with fake `ollama` and `opencode`
binaries plus symlinks to the few system tools the scripts call, and runs the
real scripts with `HOME` pointing into that sandbox. Every verb, flag, exit
code, refusal, and file-system effect in `contracts/cli.md` is asserted there.
No product script changes. stdlib `unittest`, zero dependencies, no network.

## Feature addition — `setup.sh ui`

`scripts/setup-ui.sh` (MOD-0004) is an interactive front end to the existing
commands: it picks host, tools, groups, and mode, shows the exact command, and
runs it in the foreground. A bare `setup.sh` opens it on a terminal; tools are
pre-checked from what is installed, and `core` alone is the default group.
The last successful non-dry, non-check run also writes `<repo>/.ui-state`
(gitignored, IF-0006), which seeds the boxes on the next launch. Screens are in
[ui/screens.md](ui/screens.md);
requirements REQ-UI-001…020 in
[requirements/requirements.md](requirements/requirements.md); cases
T-0160…T-0191, T-0218…T-0230.

## Feature addition — custom overlay (`../custom_llm`)

A standalone folder outside this repo holds host-local system-prompt text
(`AGENTS.md`) and skills (`skills/<name>/`). `setup.sh link` links the prompt to
`~/.config/opencode/LOCAL.md` and `~/.claude/LOCAL.md` and the skills flat into
all three skill directories; `render-configs.py` appends the text to the Codex
`developer_instructions`. The shared docs stay symlinks; the include hooks are
one line in `opencode/opencode.jsonc` and `claude/CLAUDE.md`. Spec in
[requirements/features/custom-llm.md](requirements/features/custom-llm.md),
requirements REQ-OVL-001…008, contract IF-0005, decision ADR-0007, cases
T-0200…T-0217.

## Feature addition — overlay host profiles and `list-hosts`

`<overlay>/hosts/<name>.jsonc` carries machine-local host profiles. A bare
`--host <name>` reads `hosts/<name>.jsonc` first, then `<overlay>/hosts/<name>.jsonc`; an
absolute path reads that file directly. `setup.sh list-hosts` prints every
profile as `<origin>  <spec>`; the picker shows `custom_llm` rows tagged and a
shadowed overlay copy as its absolute path. The generated marker and downgrade
guard name the resolved profile path. Spec in
[requirements/features/custom-llm.md](requirements/features/custom-llm.md),
requirements REQ-OVL-009…012 and REQ-UI-021…023, contract IF-0001 "Host spec"
and "`list-hosts` output", decision ADR-0008, cases T-0231…T-0249.

## Feature addition — host-profile overrides

A host profile may now name any key of `opencode`, `claude`, and `codex` and
win over the general source. opencode and claude drop the key whitelist and
merge the whole section; codex merges into the parsed general `config.toml`,
patches the text in place, and requires the composed text to parse to exactly
the merged document. Codex installs at `0600` and diff masking covers
credential-shaped literals in arrays and tables. Spec in
[requirements/features/host-profile-overrides.md](requirements/features/host-profile-overrides.md),
requirements REQ-HOV-001…011, contract IF-0002b, decision ADR-0009, cases
T-0253…T-0272.

## Feature addition — shared agent rules (`RULE.md`)

`RULE.md` at the repo root holds named blocks, each an `Agents:` list and a rule
text shared by those agents. Every agent body ends with a `## Shared rules`
section holding the blocks that name it. `setup.sh sync rules apply` writes that
section from `RULE.md` and propagates the body to the mirrors; `setup.sh sync
audit` fails when a source or mirror is missing the section or differs. Spec in
[requirements/features/agent-rules.md](requirements/features/agent-rules.md),
requirements REQ-RULE-001…006, contract IF-0003a, decision ADR-0010, cases
T-0273…T-0285.

## Open questions

None. All decisions are recorded in the ADRs; assumptions are listed in
[requirements/scope.md](requirements/scope.md).

## Feature addition — agent events, monitor, and hook scripts

`scripts/agent-events.py` turns each tool's native hook signal into one
canonical event record under the XDG state directory
(`~/.local/state/agent-events/<tool>-<session>.jsonl`) and runs the scripts
mapped to it: the shipped default `~/.config/agent-events/defaults.json`
(`<repo>/hooks/agent-events.json`, which notifies through `hooks/notify.sh`)
followed by the user's `~/.config/agent-events/config.json`; `monitor` prints one
row per session (`NEEDS-APPROVAL`, `NEEDS-ANSWER`, `WORKING`, `FAILED`,
`STOPPED`, `STALE`, `ENDED`). No daemon; observe-only and fail-open. Claude
hooks live in `claude/settings.json`, Codex hooks in `codex/config.toml`, and
OpenCode is covered by `opencode/plugins/agent-events.ts` (MOD-0007); `setup.sh
link` installs the script symlink and flat-links `<repo>/hooks/` and
`<overlay>/hooks/` into `~/.config/agent-events/hooks/` (`*.json` excluded),
links `defaults.json` to the repo default, plus an optional
`<overlay>/agent-events.json` as `~/.config/agent-events/config.json`. Spec in
[requirements/features/agent-events.md](requirements/features/agent-events.md),
requirements REQ-EVT-001…020, contracts IF-0007, IF-0008, IF-0009, decision
ADR-0011, cases T-0290…T-0312.
