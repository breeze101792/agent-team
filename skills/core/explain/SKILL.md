---
name: explain
description: Explain a concept, mechanism, or piece of code concisely — one-sentence answer, the mental model, then a diagram. Load when the user asks "how does this work", "explain X", or asks why something behaves as it does.
---

# Explain

Short answer, a model of how the parts relate, and a picture. Nothing the user
did not ask for.

## Shape

1. **Answer first** — one sentence that settles the question.
2. **The model** — 2 to 4 sentences on how the parts relate and why the answer
   follows.
3. **A diagram** whenever the thing has structure, sequence, or relation. This
   is required, not optional. Load the `ascii-diagram` skill to pick the form
   and check the columns.
4. **One concrete example** — numbers, units, a real case in the target
   hardware, not adjectives.

## Rules

- Depth matches the question: answer "why" with the why, "how" with the steps.
  Do not add background the user did not ask for.
- No filler: no "in summary", no restating the question, no closing paragraph.
- Concrete over abstract. A number beats a description of a number.
- Long prose only when the user asks for depth.
- If the answer needs a term the user may not know, define it in one clause
  where it first appears.
