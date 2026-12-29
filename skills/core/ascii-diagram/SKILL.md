---
name: ascii-diagram
description: Draw clear text diagrams and charts — block diagrams, flows, trees, sequence diagrams, timing and waveform diagrams, state machines, register bit maps, memory maps, packet frames, timelines, matrices, bar and line charts. Load before drawing ASCII or Unicode art for a terminal reply, Markdown doc, or source comment, or when the user asks for a diagram, bit map, frame layout, or chart in text.
---

# ASCII Diagrams

Draw the relation, not the decoration. Choose the form from what the reader must
see, draw it on a character grid, and check the columns before sending. The
verified example for every form is in `templates.md` beside this file.

## When to draw

- Draw when the relation is the point: hierarchy, flow, time, layout, or
  comparison.
- Skip the diagram when a short sentence or a small table says it better.
- One diagram per idea. Put explanation, units, and encodings below it.
- Match the character set to where the reader sees it: terminal replies and
  Markdown take Unicode; source comments, commit messages, and plain-text files
  take ASCII only.

## Pick the form

| The reader must see | Form | Template |
| --- | --- | --- |
| hierarchy or ownership | tree | `tree` |
| components and links | block diagram | `block` |
| steps and branches | flow | `flow` |
| messages over time | sequence diagram | `sequence` |
| signal levels and edges | timing / waveform | `timing` |
| states, events, guards | state machine | `fsm-simple`, `fsm-complex` |
| addresses and growth | memory map | `memory`, `stack-heap`, `stack-frame` |
| bit fields and encodings | register bit map | `bitmap` |
| bytes and fields | packet frame | `packet` |
| scheduled work over time | timeline | `timeline` |
| two-axis assignment | matrix | `matrix` |
| amounts, shares, trends | chart | `chart`, `stacked-bar`, `line-plot` |
| dense comparison | table | `table` |
| a fix to bad art | good vs bad | `good-bad` |

## Character set

- Terminal replies and Markdown: Unicode box drawing (`┌ ┐ └ ┘ ─ │ ├ ┤ ┬ ┴ ┼`),
  arrows (`▶ ◀ ▲ ▼`), and glyphs (`● █ ⋮ ≈ ≤`).
- Source comments, commit messages, and non-UTF-8 targets: ASCII only, 0x20 to
  0x7E — `+ - | > < ^ v * . # = _ :`. Prefix every line with the same comment
  leader (` * `).
- Never mix the two sets in one diagram.

## Rules

- Draw on a character grid. Box edges match in length, every row of a box is
  padded to the same width, and corners line up.
- Keep the art at 78 columns or fewer. Inside a ` * ` comment keep the body at
  76 or fewer so the prefixed line stays under 80. Shorten labels or split the
  diagram rather than wrap a line.
- No diagonal lines. Direction per form: flow left to right, hierarchy top to
  bottom, time to the right (down in a sequence), addresses increasing upward.
- Route around crossings; reroute or split the diagram when two arrows would
  cross.
- Label every arrow or edge with its event, guard, or signal. Two to four words,
  inline with the line; details go below.
- State name inside the box, nothing else. Sizes, units, encodings, and legends
  go below the diagram as bullets or one compact line.
- State the scale when length means magnitude (`1 char = 1 KB`) and put axis
  labels at the true value, not at the border.
- Use spaces, never tabs; strip trailing spaces; put the diagram in one fenced
  block.
- For more than about six elements, or when alignment is fine, build the
  diagram with a short throwaway script on a character grid and count the
  columns. Do not hand-count.

## Self-check

- Every box's top, body, and bottom lines have the same length; every corner
  meets its border.
- No line passes the width limit; the whole diagram is one character set.
- Every arrow is labelled, every number has a unit, every code has a legend.
- Read the rendered output once and fix any column off by one before sending.

## Templates

Read `templates.md` and copy the matching example before drawing a new form.
