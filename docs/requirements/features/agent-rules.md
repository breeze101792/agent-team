# Feature — shared agent rules (`RULE.md`)

Status: designed, pending build. Requirements: REQ-RULE-001…REQ-RULE-006 in
[../requirements.md](../requirements.md). Contract: IF-0003 / IF-0003a in
[../../contracts/cli.md](../../contracts/cli.md). Decision:
[ADR-0010](../../architecture/decisions/ADR-0010-shared-agent-rules.md).

## Goal

One file at the repo root, `RULE.md`, holds shared rules. A block is a named
rule text plus the list of agents it applies to. Every agent file carries, at the
end of its body, the blocks that name it, so a dispatched agent sees them without
a read step, in all three tools. The copy is not hand-maintained: `setup.sh sync
rules apply` writes it from `RULE.md`, and `setup.sh sync audit` fails when a
section is missing or differs.

A block is not a department or a pool. It is the set of agents that share one
rule: `Review` covers the four reviewers, `Read-only` covers every agent that
never edits, regardless of which pool or primary they belong to. An agent may
be in several blocks; a block must name at least two agents (a rule with one
agent belongs in that agent's own file).

A rule lives in exactly one place: a block in `RULE.md`, or one agent's own
file. Moving a rule into a block removes its copy from the agent's own
`## Guardrails`, so no rule is stated twice.

## `RULE.md`

Repo root, UTF-8, LF. Text before the first `## ` heading is an optional title
and intro; nothing in it is read.

```
## <Block name>

Agents: <name>, <name>, ...

<rule text>
```

- `## <name>` opens a block. The name is non-empty text, used in reports only.
- The first non-blank line after the heading must be `Agents: ` followed by a
  comma-separated list of agent names, each matching `[a-z0-9][a-z0-9-]*`, at
  least one, no name twice in the list. Spaces around commas are ignored.
- The block text is every line after the `Agents:` line up to the next `## `
  heading or end of file. It must be non-empty. `###` headings inside it are
  part of the text; a `## ` line always starts the next block.
- Comparison ignores trailing spaces on each line and leading and trailing blank
  lines.
- Block text must stay tool-neutral: it is copied into all three tools' agent
  files, and a mention of one tool's mechanism (`explore`, `general`, `task`,
  `spawn_agent`) raises an advisory finding on the other tools' mirrors.

Block order in the file is the order the texts appear in each agent's body.
Initial blocks are chosen from the rules already repeated across agent files;
`Read-only` and `Review` are the two clear candidates. The blocks are not the
`Teams.md` pools and are not checked against them: dispatch pools govern who may
dispatch whom, `RULE.md` governs what an agent is told.

Constraints: every agent name in `RULE.md` must have an `opencode/agents/
<name>.md` file, and every source agent must be named in at least one block.
Adding or renaming an agent updates `RULE.md` in the same change, including in
the hiring procedure in `skills/core/staffing/SKILL.md`.

What belongs in a block: a rule shared by several agents. What does not: a rule
already in `AGENTS.md`/`CLAUDE.md` (loaded for every agent), or an agent's own
duties and guardrails.

## Agent section

Each `opencode/agents/<agent>.md` body ends with:

```
## Shared rules

<block text>

<block text>
```

- One `## Shared rules` heading, then the text of each block that names the
  agent, in `RULE.md` order, separated by one blank line.
- The heading is written by the tool; it is not part of any block text.
- The section is the body's last and appears once. Nothing else in the body, the
  frontmatter, or `description` changes.
- The mirrors (`claude/agents/*.md`, `codex/agents/*.toml`) carry the section as
  ordinary body text through `sync apply`, and the audit checks it there too.

## Commands

### `setup.sh sync rules apply [--all | agent ...] [--tool claude|codex|both] [--dry-run]`

1. Read and validate `RULE.md`. A malformed file exits 2 naming
   `RULE.md:<line>` and the reason, and writes nothing. Malformed means: the file
   is missing, a block heading with no `Agents:` line, empty block text, a name
   not matching `[a-z0-9][a-z0-9-]*`, a name listed twice in one block, a name
   with no `opencode/agents/<name>.md`, or a block with one agent. This check is
   the same on every command that reads `RULE.md`; a broken file blocks them
   all. A source agent named in no block is not a parse failure: it is an audit
   hard finding (exit 1), and `rules apply` exits 2 naming it when it is one of
   the agents being applied.
2. For each named agent (every agent with `--all`): strip any `## Shared rules`
   section from the source body, append the section for its blocks, and write
   the source only when the text changed.
3. Propagate body and `description` to that agent's mirrors, by the same write
   path as `sync apply` (including its drift warning and `--tool`). An agent
   with no mirror file is skipped; the opencode-only primaries have none.
4. Run the post-apply audit over every named agent. A hard finding exits 1.

All new source and mirror texts are composed and validated in memory before the
first write; a composition or format failure exits 2 with every file untouched.

`--dry-run` prints a unified diff for each file that would change, writes
nothing, and runs no audit. No agent named and no `--all` is exit 2, like
`sync apply`. `--tool` selects the mirrors only, never which sources are written.

Editing a rule is: edit `RULE.md`, run `setup.sh sync rules apply --all`,
restart the tools.

### `setup.sh sync audit`

The audit gains one check per audited file — the source and each mirror: the
body must end with the `## Shared rules` heading and the expected block text
for that agent. Hard findings:

- `shared rule: missing section` — no heading;
- `shared rule: section differs from RULE.md (blocks: <names>)` — the heading is
  present with other text, appears more than once, or is not the last section.

`check` and a post-apply audit fold the check in, so an edit to `RULE.md` fails
every command until `rules apply` runs. A malformed or missing `RULE.md` exits 2.

## Flows

### F-RULE-1 — Add or edit a rule

1. Write the rule in the block's text in `RULE.md`; if you are moving a rule out
   of an agent's `## Guardrails`, delete it there in the same edit.
2. `bash setup.sh sync rules apply --all --dry-run` — see the diff.
3. `bash setup.sh sync rules apply --all`.
4. Restart the affected tools.

### F-RULE-2 — Hire an agent

1. Write `opencode/agents/<name>.md` and its mirrors.
2. Add `<name>` to the `Agents:` line of each block that applies.
3. `bash setup.sh sync rules apply <name>` — writes the section and its mirrors.
4. `bash setup.sh sync audit` — clean.

### F-RULE-3 — Move an agent between teams or roles

1. Add or remove `<name>` on the affected `Agents:` lines.
2. `bash setup.sh sync rules apply <name>`.

## Edge cases

| Case | Behaviour |
| --- | --- |
| `RULE.md` edited, `rules apply` not run | audit exits 1 for every file of every agent in the changed blocks, naming the agent and the block names; other agents stay `ok` |
| source body has `## Shared rules` before another section | audit reports `section differs`; `rules apply` removes it and writes the section at the end |
| body has `## Shared rules` twice | same: audit reports `section differs`; `rules apply` removes every `## Shared rules` section (heading to the next `## ` heading or EOF) and appends one |
| a `## Shared rules` section is the only thing in the body's last section and holds prose that was not written by the tool | it is removed and replaced: that heading is tool-owned and must be `rules apply`'s output |
| block text lines differ only by trailing spaces | equal; no finding, no write |
| rule text contains a `###` heading | kept as part of the block text |
| rule text contains a `## ` line | starts a new block, which then needs its own `Agents:` line; otherwise exit 2 |
| block has no `Agents:` line, or no text | exit 2 naming `RULE.md:<line>` |
| a name twice in one `Agents:` line | exit 2 naming the name |
| a block names one agent | exit 2 naming the block |
| name in `RULE.md` with no source file | exit 2 naming the name |
| source agent in no block | audit exits 1 with `shared rule: missing section` for that agent; `rules apply` exits 2 naming the agent when that agent is chosen (`--all` includes it) |
| agent in two blocks | its section carries both texts, in `RULE.md` order |
| `rules apply` on an up-to-date tree | writes nothing, exit 0; a second run is identical |
| `rules apply` names an opencode-only agent (`build`, `plan`, `design`) | source updated, no mirror created |
| mirror file absent, or `--tool` excludes it | skipped, as `sync apply` does |
| mirror body differs from its source before apply | the `sync apply` drift warning is printed before the mirror is rewritten |
| a compose or codex-TOML check fails for any file | exit 2, nothing written anywhere |
| `rules apply --dry-run` | diff printed, tree byte-identical, no audit, exit 0 |
| `rules apply` with no agent and no `--all` | exit 2 |
| `RULE.md` missing | every sync command that audits or applies rules exits 2 naming the path |

## Acceptance criteria

| ID | Criterion |
| --- | --- |
| REQ-RULE-001 | `RULE.md` at the repo root is parsed per IF-0003a; a missing file, a block without an `Agents:` line, an empty block text, an invalid name, a duplicate name in one block, or a one-agent block exits 2 naming `RULE.md:<line>` (or the name) and the reason, writing nothing; this validation is identical for every command that reads the file |
| REQ-RULE-002 | Every agent name in `RULE.md` has an `opencode/agents/<name>.md` file and every source agent is named in at least one block; a name with no file exits 2 naming it, and a source agent in no block is a hard finding naming the agent (exit 1 from `audit`, exit 2 from `rules apply`) |
| REQ-RULE-003 | An agent's section is the final part of its body: the heading `## Shared rules`, one blank line, then the text of each block naming it in `RULE.md` order separated by one blank line, to end of file; comparison ignores trailing spaces per line and surrounding blank lines; the heading appears once; the rest of the body, the frontmatter, and `description` are unchanged |
| REQ-RULE-004 | `sync-agents.py rules apply [--all | agent ...] [--tool …] [--dry-run]` composes every new source and mirror text in memory and validates it before the first write; it rewrites each named source body's section from `RULE.md`, writes only when the text changed, propagates body and description to that agent's mirrors by the `sync apply` path, and runs the post-apply audit; exit 0 clean, 1 on a post-apply hard finding, 2 on no agent or `--all`, an unknown agent, a malformed or missing `RULE.md`, a composition or format failure, or an IO error; `--dry-run` prints a unified diff per file that would change, writes nothing, and runs no audit |
| REQ-RULE-005 | The audit checks every audited file — source and mirrors — for the expected section: no heading is `shared rule: missing section`, any other body is `shared rule: section differs from RULE.md (blocks: <names>)`; both are hard findings naming the agent, exiting 1 from `audit`, `check`, and a post-apply audit; a malformed or missing `RULE.md` is exit 2 |
| REQ-RULE-006 | `setup.sh sync rules apply …` passes through to `sync-agents.py`; `setup.sh --dry-run sync rules apply …` injects `--dry-run` when absent and `setup.sh sync --dry-run rules apply …` becomes `rules apply … --dry-run`; `help` and `README.md` document the command |

## Build checklist

| File | Change |
| --- | --- |
| `RULE.md` (new, repo root) | the blocks, written from rules already repeated in agent files; each rule moved into a block is deleted from the agent's own `## Guardrails` in this change |
| `opencode/agents/*.md` (24) | the tail `## Shared rules` section, written by `sync rules apply --all`, not by hand; the moved guardrail bullets deleted |
| `scripts/sync-agents.py` | read and validate `RULE.md` (constants for the path, the `Agents:` prefix, the heading, the name regex); strip every `## Shared rules` section and append the composed section; `rules apply` subcommand with two-phase compose-then-write and the exit table in IF-0003; section check in `audit_file` for every audited file; extend the argparse usage text |
| `setup.sh` | `cmd_sync`: inject `--dry-run` for `rules apply` as for `apply`, and rewrite a leading `--dry-run` before `rules apply` (the existing leading-flag rewrite already lands it after `apply`); add the command to `help`; bash 3.2 only |
| `claude/agents/*.md`, `codex/agents/*.toml` | updated by `sync rules apply --all`; a mirror that lagged the source gets `setup.sh sync apply --all` |
| `skills/core/staffing/SKILL.md`, `CLAUDE.md` | the hire procedure adds the agent to `RULE.md` and runs `sync rules apply <agent>`; `CLAUDE.md` points to `RULE.md`, `sync rules apply`, and the audit check |
| `docs/contracts/cli.md` | refresh the `sync-agents.py` and `setup.sh` line citations in IF-0003 and the grammar rewrite table; the `setup.sh` `cmd_sync` reference is already stale |
| `tests/test_sync.py` | block R cases T-0273…T-0285 |
| `README.md` | `sync rules apply` and `RULE.md` |

Not changed by this feature: the mirror frontmatter and its sync rules, the
audit's existing findings, `render-configs.py`, `Teams.md` pools, and the agent
bodies' other sections.
