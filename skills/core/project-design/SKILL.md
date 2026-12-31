---
name: project-design
description: Project design docs playbook — writes a structured docs/ folder tree before implementation, covering requirements, scope, flows, architecture overview, per-module contracts, external contracts, data model, testing with traceability, and operations, plus optional ui/security/reference/research/hardware folders. Load this skill before writing or revising a project's design docs, or when a new project or feature needs its design pinned down before implementation.
---

# Project Design — The Design Docs Playbook

This is the playbook for the project design documentation set: the docs written
before any implementation. It defines the canonical folder tree, the module
contract template, and the quality bar. Load it before writing or revising the
design docs.

## The deliverable

- A structured `docs/` folder tree at the project root. NOT a single file.
- ONE entry point: `docs/README.md`. It indexes every doc with its ID and its
  status. Do not create a separate `docs/DESIGN.md`.
- Write design BEFORE code when the change crosses a boundary. Then the doc set
  is the gate: implementation starts only after it exists.
- Write every required folder. Within one, a file whose subject does not apply
  is marked "Not applicable — <reason>" rather than padded.
- Never invent a requirement the user did not state or imply. Mark assumptions
  as assumptions.

## The folder tree

Every project gets these required folders:

```
docs/
├── README.md          the single entry point: index of every doc, its ID, its status
├── requirements/      WHAT and WHY
│   ├── requirements.md    REQ-* numbered, each individually testable
│   ├── scope.md           must-have / should-have / out-of-scope, the MVP line
│   ├── flows.md           use cases: trigger, happy path, branches, failure/recovery
│   └── features/          one file per feature
├── architecture/      HOW it is built
│   ├── overview.md        components, responsibilities, boundaries, dependency
│   │                      direction, data flow; the modularization decision; the
│   │                      execution model, resource budget, and ownership matrix
│   ├── blueprint.md       Mermaid diagrams: structure, top-level flow, states
│   ├── messaging.md       channels, messages/events, buffer ownership, sequences
│   ├── modules/           one file per module — INTERNAL boundaries
│   ├── data-model.md      entities, fields, units, valid ranges, storage, lifetime
│   └── decisions/         ADR-*: decision, why, alternatives rejected
├── contracts/         the EDGE agreements — EXTERNAL boundaries
│   ├── api.md             REST/GraphQL (web) or host/board protocol (embedded)
│   ├── schemas.md         DB, JSON, message formats
│   ├── registers.md       register & memory map (embedded)
│   └── protocols.md       buses, framing, timing, byte order
├── testing/           HOW it is proven
│   ├── TEST_PLAN.md       strategy, host vs on-target, rigs, framework, layout
│   ├── cases.md           T-* test cases
│   └── trace.md           REQ → function → T coverage matrix
└── operations/        HOW it is built and run
    ├── build.md           toolchain, flags, commands
    ├── deploy.md          deploy / flash / release procedure
    ├── calibration.md     NVM layout, procedure, versioning
    └── repos.md           dependencies and submodules
```

### Optional folders — create only when the trigger fires

| Folder | Create when | Skip when |
| --- | --- | --- |
| `ui/` | a human interacts with it — screen, display, CLI, TUI | no user interface |
| `security/` | there is a threat surface — untrusted input, auth, secrets, network | none |
| `reference/` | code exists and needs as-built docs | design-only phase |
| `research/` | facts had to be established from sources | nothing researched |
| `hardware/` | custom board, pinout, or power/clock design | stock devkit, or no MCU |

Do NOT scaffold optional folders empty. Empty folders invite padding, which this
skill forbids.

### `ui/` layout

When `docs/ui/` exists, it holds the design guideline as two files, one
markdown file per screen, a `parts/` folder with one per-part mockup per spec,
and a `mockup/` folder with one self-contained full-page HTML demo:

```
docs/ui/
├── README.md          index: every screen, its states, its spec file
├── guidelines.md      the rulebook: tokens, control choice, states, a11y, do/don't, change log
├── guidelines.html    the reference: tokens + every component in every state, CSS inline
├── <name>.md          one per screen — layout, elements, tokens, states
├── parts/<name>.html  one per spec — an example, may drift
└── mockup/            one HTML page, CSS inline, links every screen — an example
```

`guidelines.md` and `guidelines.html` are the reference. Both are written
before any screen spec or mockup and change in the same edit.

`guidelines.md` is the rulebook every screen follows. It holds no markup; it
points at `guidelines.html` for markup and CSS. Its sections, in this order:

1. Change log — one line per deliberate change.
2. Tokens — colours, type scale, spacing, radii, shadows, motion, and the
   layout frame (page width, gutter, header and footer height, z-index scale,
   breakpoints).
3. Choosing a control — a need-to-control decision table with a "not"
   column: which control answers which interaction need.
4. Destructive actions — when a confirmation dialog is required, when an
   undo is enough, where the danger colour is allowed.
5. Screen states — default, loading, empty, error, success.
6. Feedback and text — where a message appears, button labels as verbs,
   error wording (what failed and what to do), empty-state wording, units
   and date formats.
7. Components — every component and every state.
8. Icons — one source, one size scale, icon-only buttons carry a label.
9. Accessibility — contrast, focus, labels, reduced motion.
10. Do / Don't.

Keep each section a table or a few bullets, not prose. A project overrides a
row of the choosing-a-control table only as a deliberate decision, recorded in
the change log with its reason; the screen spec states which row it followed.

`guidelines.html` is one standalone HTML page with its CSS inline, opening
directly in a browser with no server and no external assets. It defines the
tokens as CSS variables (`:root` plus a dark and a light theme class) and
shows every component the guideline names — button, dropdown, text field,
checkbox, modal, nav, inline field error, toast, banner, empty state,
spinner/skeleton — in every state, with the real class names the coder will
implement. Its markup and CSS are the canonical ones.

`docs/ui/README.md` indexes each spec markdown and its `parts/<name>.html`
beside it.

Each `<name>.md` spec cites the guideline — the `guidelines.md` section and
the class names from `guidelines.html` — and never copies markup out of an old
part. It covers every screen state: default, loading, empty, error, and
success, not only the populated one.

Each `<name>.md` spec has a per-part mockup at `docs/ui/parts/<name>.html`,
named after the spec: one self-contained HTML page per component or feature
spec, CSS inline, opening directly in a browser with no server and no external
assets. It shows that one part in every state as labelled boards, dark and
light, with a phone-width board when the part appears on mobile; each board
carries a short caption naming the state and the spec section it comes from.
Optional minimal JavaScript for demo toggles is fine.

The mockup is one HTML file with its CSS inline, not a set of files.

Parts and the mockup are examples, not references. They may drift from the
guideline. If a part, the mockup, or a screen spec contradicts the guideline,
the guideline wins.

## Module boundary vs contract boundary

`architecture/modules/` holds INTERNAL boundaries. `contracts/` holds EXTERNAL
boundaries.

Both are "contracts", which causes confusion. Use this one test:

> **Can you change both sides at the same time?**
> - **Yes** — both sides are your code → it is a **module boundary** → `architecture/modules/`
> - **No** — the other side is not yours → it is a **contract** → `contracts/`

When something spans both, SPLIT it. Never duplicate a fact in both.

- HAL — the register semantics in `contracts/registers.md`; the HAL's own
  module structure in `architecture/modules/hal.md`.
- Protocol library — the wire format in `contracts/protocols.md`; the
  library's modules in `architecture/modules/`.
- Serial CLI — the command grammar a human types in `ui/`; the
  machine-readable output format in `contracts/`.

## The module contract template

Every file in `architecture/modules/` defines BOTH sides of the module
boundary.

**Header:** purpose (one sentence) · what it MUST NOT do (its boundary) ·
dependencies and direction · state it owns and its lifetime · whether it is
internal/private.

**PROVIDES** — its public API, the only way others may reach it. For every
public function, one subsection:

```
### <function_name>

    <exact signature>

| Field | Content |
| --- | --- |
| Purpose | one sentence |
| Parameters | name; in/out; units; valid range; who owns the memory |
| Returns | every return/error code and exactly when each occurs |
| Preconditions | what must be true before the call |
| Postconditions | what is guaranteed after a successful return |
| Side effects | state it changes, other modules it notifies |
| Context | task / ISR-safe? reentrant? may it block? |
| Timing | worst-case duration, or explicitly unbounded |
```

**REQUIRES** — what it needs from other modules. Name each dependency as
`module.function()`. A module may REQUIRE only another module's PROVIDES list,
never its internals.

**OWNS** — the state it alone may touch.

**INVARIANTS** — always true regardless of call order, e.g. `count <= capacity`.

**ERRORS** — the full error-code table. One meaning per code, never reused.

**CONCURRENCY** — which context may call what; what is atomic; what needs a
lock.

**RESOURCES** — static RAM, max stack, heap use. Write "none" explicitly when
there is none.

**VERIFICATION** — clause → proof method → test ID → host or on-target. For
every clause.

Boundary rules:

- Reach a module only through its PROVIDES.
- A module may REQUIRE only another module's PROVIDES.
- Record the dependency direction. It must be acyclic.
- PROVIDES is what gets tested.

## The architecture views

Beside `modules/`, `data-model.md`, and `decisions/`, `architecture/` holds
three documents: the overview, the blueprint, and the messaging detail. Each
answers a different question and no fact is written in two of them.

### `overview.md` — the system view

Structure, boundaries, dependency direction, data flow, and the modularization
decision. It also carries three required sections; mark one "Not applicable —
<reason>" when it does not apply:

- **Execution model** — one row per task and ISR: priority, trigger or period,
  stack, deadline, and what it blocks on.
- **Resource budget** — RAM, flash, and CPU per component, with the total and
  the headroom.
- **Ownership matrix** — every peripheral, pin, and piece of shared state, and
  the one module that owns it.

`overview.md` carries no REQ → component table. `testing/trace.md` maps every
REQ to its function and test, and every module states what it owns.

### `blueprint.md` — the high-level drawings

Mermaid in fenced `mermaid` blocks, inside the markdown; no image files. Up to
three diagrams, one per question:

- the static structure — components and dependency direction
- one top-level flow — plain arrows between components
- the system state diagram — only when real states exist

Rules for every diagram:

- A caption line above the block names the question it answers and lists what
  is omitted.
- A node is a component named in `overview.md`. A node with no component is a
  review finding.
- An edge says what moves — the signal, message, or bytes. It names no
  mechanism and no payload.
- External things — hardware, network, user — use a distinct class, so the box
  boundary is visible.
- Twelve nodes is the ceiling. A bigger picture is two diagrams.

### `messaging.md` — the module-to-module detail

The detail under the blueprint arrows. Required when more than one component
exchanges data or events; otherwise "Not applicable — <reason>".

- **Channels** — one row per mechanism: name, type (queue, event flag, pub/sub
  topic, callback, pipe or socket, shared buffer), producer(s), consumer(s),
  direction, sync or async.
- **Messages and events** — one row per message: name, payload and size,
  trigger (call, timer, ISR, received packet), delivery (lossy, overwrite,
  blocking), context (ISR-safe, may block).
- **Buffer ownership** — who allocates, who frees, how many in flight.
- **Sequences** — one Mermaid sequence diagram per main exchange, so order and
  blocking points are visible.

Altitude rule: a mechanism name or payload appears only in `messaging.md`; a
component box appears only in `blueprint.md`.

## Modularization is an explicit decision

A module is not free — a boundary costs maintenance. Create a module only when
a real trigger justifies it:

- real duplication exists
- the logic must be testable in isolation
- the logic must be portable across platforms
- multiple contributors need a boundary
- a requirement demands isolation, such as a real-time hot path

Do NOT create a module for tidiness. Every abstraction must trace to a named
requirement or to real duplicated code (YAGNI).

`architecture/overview.md` states the modularization decision explicitly:
either the module list, or "single module; no internal boundaries needed —
<reason>". A small project with zero module files is a PASSING design, not a
gap.

## Proof and traceability

A document alone cannot prove software works. Only execution can. A contract
clause is a claim; a test is what falsifies or confirms it.

Three artifacts, all required:

- the contract — in `architecture/modules/`
- the proof — tests in the project's own test layout
- the trace — `testing/trace.md`

Rule: **every contract clause names how it is verified, or is explicitly marked
`unverified`.** Unverified is allowed. Silently unverified is forbidden.

| Method | Proves | Cannot prove |
| --- | --- | --- |
| host unit test | logic, error codes, ranges, invariants | timing, real registers, ISR behaviour |
| integration + mock | module boundaries, bus failure paths | real silicon quirks |
| on-target / HIL | timing, power, register behaviour, boot | rare races |
| static analysis | a bug class is absent | that the logic is right |
| inspection / review | intent vs implementation | anything untested |

## ID scheme

Prefixes are stable and never reused:

| Prefix | Meaning |
| --- | --- |
| `REQ-<AREA>-NNN` | requirement |
| `MOD-NNNN` | module |
| `IF-NNNN` | contract / interface |
| `T-NNNN` | test |
| `ADR-NNNN` | decision |
| `RISK-NNNN` | risk |
| `ERR-<PART>-NNN` | erratum workaround |

`testing/trace.md` answers two questions in one glance:

- Does every REQ have a proving T?
- Does every T trace to a REQ?

A test with no requirement is scope creep. A requirement with no test is an
unkeepable promise.

## Domain profiles

The tree shape never changes. Only the leaves change. `/design` takes a
`--profile` (or infers it):

| Folder | embedded | web | cli | library |
| --- | --- | --- | --- | --- |
| `requirements/` | device behaviour | features, user stories | command behaviour | API behaviour |
| `architecture/` | drivers, ISRs, tasks | services, components, data layer | command dispatch, io | modules, parsing |
| `contracts/` | registers, protocols, ICD | REST, schemas, events | args, exit codes, formats | public API, ABI, semver |
| `testing/` | host + HIL, timing, power | unit, integration, E2E | golden files, exit codes | API contract tests |
| `operations/` | build, flash, calibrate | build, deploy, migrate | package, release | publish, version |
| `hardware/` *(opt)* | MCU, pins, power | — dropped | — dropped | — dropped |
| `ui/` *(opt)* | display, controls, CLI | screens, tokens, a11y | TUI, help text | — dropped |

## The workflow

1. Determine the domain profile and the project scope.
2. Survey the project first — manifests, source, existing docs. Never guess
   structure.
3. Decide the modularization answer. Justify each module. Cut every module that
   no trigger justifies.
4. Write the required folders. Instantiate optional folders only on trigger.
5. For each module, write the PROVIDES/REQUIRES contract with its verification
   map.
6. Write `testing/trace.md` mapping every REQ to a T and back.
7. Hand the draft to `challenger` before calling it done.
8. Keep the doc set complete before implementation starts.

## Quality bar

- One entry point: `docs/README.md`. No separate `docs/DESIGN.md`.
- Every requirement numbered and individually testable. No "fast", no
  "user-friendly".
- Every number carries units and a source.
- Every contract clause has a verifier or is marked `unverified`.
- Prefer tables over prose.
- Cite `file:line`, datasheets, or doc URLs where a fact came from somewhere.
- Keep a running decision log and an open-questions list rather than guessing.

## Who writes it

Two stages produce these docs, and which agent plays them depends on the tool.

- **opencode** has a primary for each stage: `plan` settles the decision and
  writes nothing; `design` authors and assembles the docs.
- **Claude Code and Codex** have no `plan` or `design` primary, so the main agent
  plays both. Plan mode is the read-only stage and writes nothing; outside plan
  mode the main agent plays the design stage and authors and assembles the docs.

In every tool the design stage writes `docs/**` only, never source and never a
project-root file. It consults the design specialists for the deep sections,
then writes the final text itself:

- `product-designer` — requirements, scope, and flows (`requirements/`).
- `arch-designer` — `architecture/`, `contracts/`, `reference/`, and the data model.
- `ui-designer` — the `ui/` folder when one exists.
- `hardware-engineer` — the `hardware/` folder when one exists.
- `researcher` — when a fact must be established.
- `financial-researcher` — the `research/` folder for financial research.
- `challenger` — attack the finished draft before it is called done.

On opencode, `design` can dispatch `product-designer`, `ui-designer`,
`arch-designer`, `challenger`, `researcher`, `financial-researcher`,
`hardware-engineer`, `arch-reviewer`, `firmware-reviewer`, `code-reviewer`,
`security-reviewer`, `explore`, and the generic `general` helper. It cannot dispatch `tester`,
`toolchain-engineer`, `debugger`, any implementer, `harness-engineer`,
`recruiter`, `ai`, or another primary.

The design stage never offloads the writing to a subagent. It collects each
specialist's findings and writes the `docs/` tree itself.

### Design-time versus after-implementation ownership

Two required folders have no design-time specialist: `testing/` and
`operations/`. The design stage drafts their design-time content itself; `tester`
and `toolchain-engineer` own each folder from implementation on, under their
standing charters:

| Folder | Design-time author | Owner after implementation |
| --- | --- | --- |
| `testing/` | design stage | `tester` |
| `operations/` | design stage | `toolchain-engineer` |

On opencode, `design` cannot dispatch `tester` or `toolchain-engineer`. The
design-time text for these folders is strategy-level, and the owner refines it
immediately after implementation. `hardware/` is optional:
`hardware-engineer` owns it at design time and after, and the design stage
consults it when the folder exists.

## Guardrails

- One entry point: `docs/README.md`. Do not create a separate `docs/DESIGN.md`.
- Write design BEFORE code when the change crosses a boundary. Then the doc set
  is the gate.
- A folder with no real content is not created. Mark a required section "Not
  applicable — <reason>" rather than padding it.
- Every requirement numbered and testable. No "fast", no "user-friendly".
- Every number carries units and a source. Every contract clause has a verifier
  or is marked `unverified`.
- Never invent a requirement the user did not state or imply. Mark assumptions
  as assumptions.
- Prefer tables over prose.
- Never create a module that no trigger justifies.
- No source code edits — this produces documentation only.
- Ask when a decision is genuinely ambiguous rather than guessing.
