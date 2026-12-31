# Scope

## Must-have

- `tests/harness.py`: sandbox creation, path guards, command runner, tree
  snapshot, no-write assertion, failure diagnostics.
- `tests/fakes/ollama` and `tests/fakes/opencode`: the two external binaries the
  scripts call, emulated per `contracts/fakes.md`.
- End-to-end cases for every verb and flag in `contracts/cli.md`, listed in
  `testing/cases.md`.
- The bash 3.2 static check (`README.md:183-185`).
- One opt-in case for the real `opencode` verify path.
- Custom overlay feature (`docs/requirements/features/custom-llm.md`):
  `setup.sh link` linking the standalone `../custom_llm` prompt and skills,
  `render-configs.py` appending the overlay prompt to the Codex
  `developer_instructions`, and overlay host profiles
  (`<overlay>/hosts/<name>.jsonc`) resolved by `--host`/`HOST_PROFILE` across
  `setup.sh`, the renderer, `setup.sh list-hosts`, and the picker. Cases
  T-0200…T-0249.
- Shared agent rules feature (`docs/requirements/features/agent-rules.md`):
  `RULE.md` at the repo root, the `## Shared rules` section carried at the end
  of each agent body, `setup.sh sync rules apply` rewriting it and propagating
  mirrors, and the audit failure for a missing or differing section. Cases
  T-0273…T-0285.
- Agent events feature (`docs/requirements/features/agent-events.md`):
  `scripts/agent-events.py emit` appends canonical events from all three tools
  to per-session JSONL under the XDG state dir and runs scripts the user maps
  to them; `monitor` prints one row per session; `claude/settings.json`,
  `codex/config.toml`, and `opencode/plugins/agent-events.ts` carry the hook
  wiring; `setup.sh link` installs the script symlink, the hook directory (`<repo>/hooks`, `<overlay>/hooks`), the shipped default config `<repo>/hooks/agent-events.json` as `defaults.json`, and the optional overlay `agent-events.json` as `config.json`, which is merged after the default. Cases T-0290…T-0312.

## Should-have

- Keep-on-failure sandbox with `KEEP_SANDBOX=1`.
- Per-case timing not asserted; the whole suite stays under 60 s on a laptop.

## Out of scope

| Not covered | Reason |
| --- | --- |
| Unit tests of internal functions | The decision is black-box end-to-end (ADR-0001). Internals are exercised through the CLI. |
| Real `ollama pull` | Multi-gigabyte network transfer; the fake records the argv instead. |
| Running under a real bash 3.2 binary | No macOS runner in this repo; a static construct check substitutes (ADR-0001, RISK-0004). |
| CI wiring | The repo has no `.github/` and no CI runner; the suite is run by hand. |
| Windows | The scripts are POSIX shell. |
| Refactoring the scripts for testability | Forbidden by REQ-TEST-018. |
| Testing the agents' runtime behaviour | The subject is the three scripts. |
| Populating `../custom_llm` | Setup creates the empty folder and `skills/` on the first `link`; the prompt and skill contents stay the user's. |
| Overlay agents, commands, or per-skill groups | The overlay carries `AGENTS.md`, `skills/`, and `hosts/` only (features/custom-llm.md). |
| Selecting the overlay copy of a same-name repo host by a bare spec | The repo copy wins a same-name overlay copy; the overlay copy is selected only by its absolute path (`--host /abs/path`), by design (ADR-0008). |
| Verifying that the tools actually load `LOCAL.md` | Native include behaviour is established from tool docs/binaries (ADR-0007); the suite asserts what setup installs. |
| Running the real Claude Code, Codex, or OpenCode binaries against the installed hooks | The suite asserts the installed hook entries and the emit/monitor behaviour from recorded payload shapes; live hook firing depends on tool versions and Codex hook trust (`deploy.md`, ADR-0011). |
| A daemon, a web dashboard, or cross-session aggregation beyond reading the JSONL files | Rejected in ADR-0011; `monitor` is one-shot and stateless. |
| Blocking, approving, or answering on the agent's behalf | Observe-only (REQ-EVT-005); permission and question decisions stay in the tool's own window. |

## Assumptions

| ID | Assumption |
| --- | --- |
| A-1 | `python3` is 3.11 or newer on the host (renderer needs `tomllib`). |
| A-2 | The host is Linux or macOS with POSIX symlinks. |
| A-3 | The subject under test is the working tree, including uncommitted edits and untracked files, except that the sandbox replaces the root `hosts/` directory (A-4). |
| A-4 | The sandbox never copies the user's host profiles. Each sandbox's `repo/hosts/` holds only the two fixture profiles `tests/profiles/fixture.jsonc` and `tests/profiles/other.jsonc`, which are versioned with the tests and carry no unexpanded `${NAME}`. Changes to the repo's `hosts/` cannot affect the suite; a fixture profile that references an unset variable makes the cases that read it fail loudly. |
| A-5 | `bash`, `python3`, `basename`, `dirname`, `readlink`, `mkdir`, `rm`, `mv`, `ln`, `cat` exist on the host; they are the only external commands `setup.sh` calls. `scripts/setup-ui.sh` calls none besides `bash` (and `bash` only for `setup.sh list-groups`, `setup.sh list-hosts`, and the composed command). |
| A-6 | opencode and Claude Code skip an unreadable include path; a symlink whose target is gone fails the read with ENOENT, which both treat the same as a missing file (researcher: opencode binary `readFileString` NotFound path; Claude Code memory loader `ENOENT` return). Loaded by the fixed `instructions` and `@` hooks in the general sources (ADR-0007). |

## Known product behaviour pinned, not fixed

- Under `--group`, every linked entry is filtered by group name; the opencode
  plugin `agent-identity` belongs to no group, so a group-selected link drops
  it (IF-0001a). The suite pins the observed behaviour in T-0080 and T-0081.
  Changing it is a product decision, out of scope here.
- `setup render` renders one tool per process: a failure in a later tool does
  not roll back an earlier tool's target (IF-0001, REQ-TEST-021).
- A failing `ollama pull` exits with `ollama`'s own status (IF-0001).
