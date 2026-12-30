# ADR-0009 — host-profile overrides for every tool key

Status: implemented. Spec:
[../../requirements/features/host-profile-overrides.md](../../requirements/features/host-profile-overrides.md).

## Context

A host profile (`hosts/<host>.jsonc`) could only carry the keys the renderer
listed: `opencode` was restricted to `model`, `provider`, `policies`, `claude`
to `env`, and `codex` could only inject keys the general `codex/config.toml`
did not set. Any other host-specific setting had to go into the shared general
file, where it applied to every machine.

The request: a host profile may name any setting of any of the three tools and
win over the general source.

## Decision

- Drop the per-section key whitelists for `opencode` and `claude`; the existing
  `deep_merge` already applies the override (objects recurse, everything else
  replaces). Top-level profile keys stay closed.
- Merge rule is one rule for all three tools: objects recurse, arrays and
  scalars replace, no delete, `null` and non-finite numbers rejected, an
  object/non-object clash is an error.
- Codex: parse the general TOML, deep-merge the host section over it, patch
  the general text in place (rewrite an assignment, insert into an existing
  table body, emit a new table at the marker), then parse the composed text
  and require it to equal the merged document exactly. A patch the text cannot
  express fails loudly.
- `developer_instructions` precedence: general, then host, then the overlay
  `AGENTS.md` append.
- Codex target mode becomes `0600`, and diff masking covers credential-shaped
  literals anywhere on a diff line, because a host profile can now carry a
  secret in a codex table or array.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Parse the general TOML and re-emit the whole file | Drops every comment and the hand-maintained layout of `codex/config.toml` (OMX block, section notes, `[projects."…"]` headers). |
| Keep the whitelists and widen them to known schema keys | Tracks three external schemas forever; a new opencode or Claude Code setting is blocked until the renderer is edited. |
| Keep codex injection-only and move overridable keys into every host profile | Duplicates the general defaults into every profile; the general file can no longer carry a default a host may override. |
| Patch codex text without a structural check | A missed dotted key or inline table emits a wrong-named root key that parses, silently. The parse-and-compare check costs one `tomllib.loads`. |
| Delete syntax (`null` unsets a key) | Removing a key from a TOML text patch has no simple form; adding it later can reuse the same parse-and-compare check. |

## Consequences

- A profile typo in a claude or codex key installs cleanly (parse-valid, wrong
  key); only opencode has real-binary verification. Accepted in exchange for
  accepting any setting.
- A codex override stays valid only while the general file keeps that key as a
  single-line assignment or under a `[table]` header. An inline table or
  dotted assignment with a changed child fails loudly with an actionable
  message.
- Existing profiles render byte-identical.
