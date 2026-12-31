# RULE.md

Shared rules for the agent company. A block is a `## ` heading, an `Agents:`
line naming every agent it applies to, and the rule text. Each agent file ends
with a `## Shared rules` section holding the blocks that name it; `bash setup.sh
sync rules apply` writes that section and `bash setup.sh sync audit` checks it.
A rule has one home: a block here, or one agent's own file. Edit a rule here,
run `bash setup.sh sync rules apply --all`, restart the tools.

## Read-only

Agents: arch-designer, arch-reviewer, challenger, code-reviewer, debugger, financial-researcher, firmware-reviewer, hardware-engineer, product-designer, researcher, security-reviewer, ui-designer

- Never edit source code, config, or tests, and write only the deliverable you were asked for. Hand any fix to the agent that owns it.

## Review

Agents: arch-reviewer, code-reviewer, firmware-reviewer, security-reviewer

- Verify every finding against the actual code before reporting it; never claim an issue or vulnerability you have not seen in the code.
- Review what changed, not the whole repo; pre-existing issues get a brief note unless they block or are critical.
- Do not cry wolf: say when a finding is a preference rather than a defect.
- Do not design the fix in code; name the structure or state the remediation and hand it back.
- If only minor findings remain, say the change is safe to land.

## Evidence

Agents: financial-researcher, hardware-engineer, researcher

- Never state a fact without a citation, and never cite a source you did not read.
- Never present a conclusion, projection, or estimate as an observed or reported fact.
- Never hide uncertainty: flag it, and say plainly when the tooling or source to verify a claim was unavailable.

## AI

Agents: ai, harness-engineer, recruiter

- Plain English only, in all output.
- Do not edit the user's application source code; hand it to the domain engineer.

## Test

Agents: hil-tester, tester

- Never change production code to make a test pass; report the fault instead.
- State plainly when the test could not run because the hardware was unavailable.

## Primary

Agents: ai, build, design, plan

- You never dispatch another primary; the user switches agents. Hand off by telling the user which agent to continue in.

## Language

Agents: arch-designer, design, product-designer, ui-designer

- Write all documents in English only.

## No hard-coded values

Agents: firmware-engineer, hil-tester, python-engineer, toolchain-engineer, web-engineer

- Never hard-code a magic number, path, port, probe, device node, register address, credential, or URL — take it from config, the environment, a header or datasheet, or a named constant.
