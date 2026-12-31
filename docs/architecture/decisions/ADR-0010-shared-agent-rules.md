# ADR-0010 — shared agent rules carried in the body, written from `RULE.md`

Status: designed, pending build. Spec:
[../../requirements/features/agent-rules.md](../../requirements/features/agent-rules.md).

## Context

Several agent files restate the same rule: every reviewer says never edit, the
reviewers repeat "verify each finding", the read-only analysts all say never
write. The repo wants one place to state such a rule, and each agent to see the
rules that apply to it when it is dispatched, in every tool.

An agent body has no include mechanism. opencode, Claude Code, and Codex each
take the file's own text as the agent prompt, and the mirrors copy the body
verbatim. A rule therefore has to be in the body to be seen.

The agents that share a rule are not the dispatch pools in `Teams.md`: "never
edit" spans reviewers, analysts, designers, and planners across five pools, and
"hand firmware to `firmware-reviewer`" is one agent's own rule. A block is
therefore a named set of agents, unrelated to the pools.

## Decision

- `RULE.md` at the repo root is the source of truth. A block is a `## ` heading,
  an `Agents:` list, and a rule text.
- An agent may be named by several blocks. Its source body ends with one
  `## Shared rules` section holding the texts of every block naming it, in file
  order.
- `setup.sh sync rules apply` composes the new source and mirror texts, validates
  all of them, then writes; it then propagates the body to the mirrors through
  the existing `apply` path.
- `setup.sh sync audit` fails when an audited file — source or mirror — is
  missing the section or differs from `RULE.md`. The copy is checked, not
  trusted, in every file the tools read.
- A rule has one home: a block or one agent's own file. Moving a rule into a
  block deletes its per-agent copy in the same change.
- The section is the body's last and is replaced wholesale on apply, so the
  check is one suffix comparison and the update is idempotent. Duplicate
  `## Shared rules` sections are stripped, not merged.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Tell the agent to read `RULE.md` | A subagent may skip the read; the rule must be in the prompt |
| Assemble the block into the prompt at render time (opencode `instructions`, Codex `developer_instructions`) | No per-agent include exists; a shared include is not per agent; Claude Code has no hook for subagent prompts |
| One block per `Teams.md` pool | The pools are dispatch boundaries, not rule boundaries; the rules that repeat span pools, so a pool block either duplicates them or grows `If you review: …` clauses |
| One block per agent, no sharing | Nothing is shared; the file becomes a second copy of each agent |
| Hand-copy the section into 24 bodies and rely on review | Drift across 24 files and 3 tools is certain; the audit makes the copy safe |
| A shared `## Everyone` block composed separately | A block with every agent named does the same job with no extra mechanism |

## Consequences

- Editing a rule is: edit `RULE.md`, run `sync rules apply --all`, restart the
  tools. The audit fails until that runs, in every file.
- `RULE.md` is a hard dependency of every sync command: a malformed block blocks
  `check`, `audit`, `apply`, and `rules apply` alike. Strict is the point — a
  broken file must be fixed before any agent prompt is written from it.
- A rule edit is a wide diff across agent files; per-agent history carries the
  rule text, and `RULE.md` is the only place it is authored.
- Adding or renaming an agent requires an edit to an `Agents:` line in the same
  change; the audit rejects an agent with no block and a block naming a missing
  agent.
