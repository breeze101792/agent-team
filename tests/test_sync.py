"""Cases F — sync (T-0100…T-0121)."""

from __future__ import annotations

import re

from tests import fixtures, harness

SOURCE = "repo/opencode/agents/code-reviewer.md"
CLAUDE_MIRROR = "repo/claude/agents/code-reviewer.md"
CODEX_MIRROR = "repo/codex/agents/code-reviewer.toml"
SOURCE_DIR = "repo/opencode/agents"
HOSTS_DIR = "repo/hosts"
BROKEN_PROFILE = "repo/hosts/broken.jsonc"
BROKEN_PROFILE_BODY = '{\n  "pull": [\n'
AGENT = "code-reviewer"
NO_MIRROR_AGENTS = ("build", "design", "plan")
DRIFT_LINE = "\nA hand edit that the other copy does not carry.\n"
CODEX_DRIFT_LINE = "A hand edit that the other copy does not carry."
FOREIGN_KEY = "mode: primary"
MODEL_KEY_LINE = 'model = "x"\n'
HOST_MODEL = fixtures.HOST_MODEL
LEAK_TEXT = "`task` tool"
FENCE = "---"
CODEX_OPEN = 'developer_instructions = """'
CODEX_CLOSE = '"""'
CLAUDE_TOOLS_PREFIX = "tools:"
CODEX_NAME_PREFIX = "name ="
MIRROR_COLUMNS = 2
AGENT_COLUMN_GAP = r"\s{2,}"


def markdown_body(text: str) -> str:
    """The text after the closing frontmatter fence, as the sync reads it."""
    lines = text.split("\n")
    close = lines.index(FENCE, 1)
    return "\n".join(lines[close + 1 :]).strip("\n")


def drift_markdown(sandbox: harness.Sandbox, path: str) -> None:
    """Append a line to a markdown mirror body, without touching frontmatter."""
    sandbox.append_text(path, DRIFT_LINE)


def drift_source(sandbox: harness.Sandbox, path: str) -> None:
    """Insert a body line before the shared-rule section, keeping it last."""
    text = sandbox.read_text(path)
    anchor = "\n## Shared rules\n"
    assert anchor in text, f"{path}: no shared-rule section"
    sandbox.write_text(
        path, text.replace(anchor, f"\n{CODEX_DRIFT_LINE}\n{anchor}", 1)
    )


def remove_shared_section(text: str) -> str:
    """Drop the trailing `## Shared rules` section from an agent file."""
    marker = "\n## Shared rules\n"
    index = text.rfind(marker)
    assert index != -1, "no shared-rule section"
    return text[:index]


def drift_codex(sandbox: harness.Sandbox, path: str) -> None:
    """Append a line inside the codex TOML body block."""
    text = sandbox.read_text(path)
    index = text.rfind(CODEX_CLOSE)
    sandbox.write_text(path, text[:index] + CODEX_DRIFT_LINE + "\n" + text[index:])


def insert_after(sandbox: harness.Sandbox, path: str, anchor: str, line: str) -> None:
    """Insert one line directly after the first line that starts with `anchor`."""
    lines = sandbox.read_text(path).split("\n")
    index = next(i for i, text in enumerate(lines) if text.startswith(anchor))
    lines.insert(index + 1, line)
    sandbox.write_text(path, "\n".join(lines))


def add_foreign_key_to_claude_mirror(sandbox: harness.Sandbox) -> None:
    insert_after(sandbox, CLAUDE_MIRROR, "name:", FOREIGN_KEY)


def list_rows(stdout: str) -> list[tuple[str, list[str]]]:
    """Parse `sync list` output into (agent, cells) rows, skipping the header."""
    rows = []
    for line in stdout.splitlines()[1:]:
        if not line.strip():
            continue
        parts = re.split(AGENT_COLUMN_GAP, line.strip())
        rows.append((parts[0], parts[1:]))
    return rows


class SyncCases(harness.SandboxTestCase):
    def test_t0100_list_reports_every_agent(self) -> None:
        """T-0100: `sync list` shows one row per source agent and its mirror state."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        result = sandbox.run(["sync", "list"])
        self.assertExit(result, 0)
        sources = sorted(
            key.rsplit("/", 1)[1][: -len(".md")]
            for key, entry in before.items()
            if key.startswith(SOURCE_DIR + "/") and entry.kind == "file"
        )
        self.assertTrue(sources, "the copy carries no opencode agent")
        rows = list_rows(result.stdout)
        self.assertEqual(
            [name for name, _ in rows], sources, result.describe()
        )
        for name, cells in rows:
            self.assertEqual(
                len(cells), MIRROR_COLUMNS, f"{name}: {cells}\n{result.describe()}"
            )
            missing = name in NO_MIRROR_AGENTS
            expected = ["missing", "missing"] if missing else ["ok", "ok"]
            self.assertEqual(cells, expected, f"{name}\n{result.describe()}")
        sandbox.assert_unchanged(before)

    def test_t0101_drift_is_reported_by_both_front_ends(self) -> None:
        """T-0101: `setup sync` and `sync check` both exit 1 on a drifted mirror."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        through_setup = sandbox.run(["setup", "sync"])
        self.assertExit(through_setup, 1)
        self.assertOnStdout(AGENT, through_setup)
        self.assertOnStdout("claude", through_setup)
        self.assertOnStdout("body", through_setup)
        direct = sandbox.run(["sync", "check", AGENT])
        self.assertExit(direct, 1)
        self.assertOnStdout("drift", direct)
        self.assertOnStdout(AGENT, direct)
        self.assertOnStdout("body", direct)

    def test_t0102_apply_dry_run_shows_the_diff_and_writes_nothing(self) -> None:
        """T-0102: `apply --dry-run` prints a diff, exits 0, writes nothing."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        before = sandbox.snapshot()
        result = sandbox.run(["sync", "apply", AGENT, "--dry-run"])
        self.assertExit(result, 0)
        self.assertOnStdout("update", result)
        self.assertOnStdout("---", result)
        sandbox.assert_unchanged(before)

    def test_t0103_apply_updates_the_mirror_and_audits_clean(self) -> None:
        """T-0103: `apply` copies the body and the run ends clean."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        source_body = markdown_body(sandbox.read_text(SOURCE))
        result = sandbox.run(["sync", "apply", AGENT])
        self.assertExit(result, 0)
        self.assertOnStdout("clean", result)
        self.assertEqual(
            markdown_body(sandbox.read_text(CLAUDE_MIRROR)),
            source_body,
            result.describe(),
        )

    def test_t0104_tool_flag_limits_apply_to_one_mirror(self) -> None:
        """T-0104: `apply --tool claude` fixes the claude mirror and leaves codex."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        drift_codex(sandbox, CODEX_MIRROR)
        source_body = markdown_body(sandbox.read_text(SOURCE))
        result = sandbox.run(["sync", "apply", AGENT, "--tool", "claude"])
        self.assertExit(result, 0)
        self.assertEqual(
            markdown_body(sandbox.read_text(CLAUDE_MIRROR)),
            source_body,
            result.describe(),
        )
        self.assertIn(
            CODEX_DRIFT_LINE, sandbox.read_text(CODEX_MIRROR), result.describe()
        )
        still = sandbox.run(["sync", "check", AGENT, "--tool", "codex"])
        self.assertExit(still, 1)

    def test_t0105_apply_all_warns_and_succeeds(self) -> None:
        """T-0105: `apply --all` rewrites every mirror, warns, and exits 0."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        result = sandbox.run(["sync", "apply", "--all"])
        self.assertExit(result, 0)
        self.assertOnStdout("warning", result)
        self.assertOnStdout("--all", result)

    def test_t0106_apply_needs_an_agent(self) -> None:
        """T-0106: `apply` with no agent and no `--all` is a usage error."""
        result = self.sandbox().run(["sync", "apply"])
        self.assertExit(result, 2)
        self.assertOnStderr("name at least one agent", result)

    def test_t0107_unknown_agent_is_a_usage_error(self) -> None:
        """T-0107: `apply bogus` names an agent that does not exist."""
        result = self.sandbox().run(["sync", "apply", "bogus"])
        self.assertExit(result, 2)
        self.assertOnStderr("unknown agent", result)

    def test_t0108_tool_flag_must_follow_the_action(self) -> None:
        """T-0108: `--tool` before the action word is an argparse usage error."""
        result = self.sandbox().run(["sync", "--tool", "claude", "check"])
        self.assertExit(result, 2)

    def test_t0109_check_ignores_the_unselected_mirror(self) -> None:
        """T-0109: `check --tool codex` exits 0 while the claude mirror drifts."""
        sandbox = self.sandbox()
        drift_markdown(sandbox, CLAUDE_MIRROR)
        result = sandbox.run(["sync", "check", AGENT, "--tool", "codex"])
        self.assertExit(result, 0)

    def test_t0110_a_foreign_frontmatter_key_fails_audit_and_check(self) -> None:
        """T-0110: `mode` in a Claude mirror is a hard audit finding."""
        sandbox = self.sandbox()
        add_foreign_key_to_claude_mirror(sandbox)
        audited = sandbox.run(["sync", "audit"])
        self.assertExit(audited, 1)
        self.assertOnStdout("foreign key: `mode`", audited)
        checked = sandbox.run(["setup", "sync"])
        self.assertExit(checked, 1)
        self.assertOnStdout("foreign key: `mode`", checked)

    def test_t0111_a_model_key_fails_audit(self) -> None:
        """T-0111: a top-level `model` key in a mirror is a hard finding."""
        sandbox = self.sandbox()
        sandbox.append_text(CODEX_MIRROR, "\n" + MODEL_KEY_LINE)
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 1)
        self.assertOnStdout("`model` key", result)

    def test_t0112_a_host_model_id_fails_audit(self) -> None:
        """T-0112: a model ID a host profile names is a hard finding."""
        sandbox = self.sandbox()
        sandbox.append_text(SOURCE, f"\nModel note: {HOST_MODEL} is available.\n")
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 1)
        self.assertOnStdout(f"model: {HOST_MODEL} is a host model ID", result)

    def test_t0113_a_tool_specific_phrase_only_warns(self) -> None:
        """T-0113: another tool's mechanism named in a body is advisory."""
        sandbox = self.sandbox()
        text = sandbox.read_text(CODEX_MIRROR)
        head, _, tail = text.partition(CODEX_OPEN)
        sandbox.write_text(CODEX_MIRROR, f"{head}{CODEX_OPEN}\n{LEAK_TEXT}\n{tail}")
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 0)
        warnings = [
            line for line in result.stdout.splitlines() if line.startswith("warn")
        ]
        self.assertTrue(warnings, result.describe())
        self.assertTrue(
            any("codex" in line for line in warnings), result.describe()
        )
        self.assertOnStdout("tool-specific", result)

    def test_t0114_an_unloadable_profile_fails_the_audit(self) -> None:
        """T-0114: a host profile that will not parse exits 2 naming the file."""
        sandbox = self.sandbox()
        sandbox.write_text(BROKEN_PROFILE, BROKEN_PROFILE_BODY)
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 2)
        self.assertOnStderr("broken.jsonc", result)

    def test_t0115_no_host_profiles_fails_the_audit(self) -> None:
        """T-0115: with no `hosts/` directory the audit cannot run."""
        sandbox = self.sandbox()
        sandbox.remove(HOSTS_DIR)
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 2)
        self.assertOnStderr("no host profiles to audit against", result)

    def test_t0116_apply_keeps_the_other_frontmatter_values(self) -> None:
        """T-0116: `apply` copies body and description only, never other keys."""
        sandbox = self.sandbox()
        claude_tools = next(
            line
            for line in sandbox.read_text(CLAUDE_MIRROR).splitlines()
            if line.startswith(CLAUDE_TOOLS_PREFIX)
        )
        codex_name = next(
            line
            for line in sandbox.read_text(CODEX_MIRROR).splitlines()
            if line.startswith(CODEX_NAME_PREFIX)
        )
        drift_source(sandbox, SOURCE)
        result = sandbox.run(["sync", "apply", AGENT])
        self.assertExit(result, 0)
        claude_after = sandbox.read_text(CLAUDE_MIRROR)
        self.assertIn(CODEX_DRIFT_LINE, claude_after, result.describe())
        self.assertIn(claude_tools, claude_after, result.describe())
        codex_after = sandbox.read_text(CODEX_MIRROR)
        self.assertIn(CODEX_DRIFT_LINE, codex_after, result.describe())
        self.assertIn(codex_name, codex_after, result.describe())

    def test_t0117_check_tool_claude_ignores_a_codex_drift(self) -> None:
        """T-0117: `check --tool claude` exits 0 while the codex mirror drifts."""
        sandbox = self.sandbox()
        drift_codex(sandbox, CODEX_MIRROR)
        result = sandbox.run(["sync", "check", "--tool", "claude"])
        self.assertExit(result, 0)

    def test_t0118_missing_sync_helper(self) -> None:
        """T-0118: a missing sync helper exits 1 and names it."""
        sandbox = self.sandbox()
        sandbox.remove(fixtures.SYNC_HELPER)
        result = sandbox.run(["setup", "sync"])
        self.assertExit(result, 1)
        self.assertOnStderr("Sync helper not found", result)

    def test_t0119_both_dry_run_rewrites_write_nothing(self) -> None:
        """T-0119: both `sync --dry-run apply` forms write nothing and exit 0."""
        after_token = self.sandbox()
        drift_markdown(after_token, CLAUDE_MIRROR)
        before = after_token.snapshot()
        first = after_token.run(["setup", "sync", "--dry-run", "apply", AGENT])
        self.assertExit(first, 0)
        self.assertOnStdout("update", first)
        after_token.assert_unchanged(before)

        before_token = self.sandbox()
        drift_markdown(before_token, CLAUDE_MIRROR)
        before = before_token.snapshot()
        second = before_token.run(["setup", "--dry-run", "sync", "apply", AGENT])
        self.assertExit(second, 0)
        self.assertOnStdout("update", second)
        before_token.assert_unchanged(before)

    def test_t0120_post_apply_audit_failure_still_updates_the_body(self) -> None:
        """T-0120: a foreign key left in the mirror fails the run after the write."""
        sandbox = self.sandbox()
        add_foreign_key_to_claude_mirror(sandbox)
        drift_markdown(sandbox, CLAUDE_MIRROR)
        source_body = markdown_body(sandbox.read_text(SOURCE))
        result = sandbox.run(["setup", "sync", "apply", AGENT])
        self.assertExit(result, 1)
        self.assertOnStdout("foreign key: `mode`", result)
        self.assertEqual(
            markdown_body(sandbox.read_text(CLAUDE_MIRROR)),
            source_body,
            result.describe(),
        )

    def test_t0121_post_apply_dry_run_skips_the_audit(self) -> None:
        """T-0121: `apply --dry-run` exits 0 and never audits."""
        sandbox = self.sandbox()
        add_foreign_key_to_claude_mirror(sandbox)
        drift_markdown(sandbox, CLAUDE_MIRROR)
        before = sandbox.snapshot()
        result = sandbox.run(["setup", "sync", "apply", AGENT, "--dry-run"])
        self.assertExit(result, 0)
        self.assertNotIn(
            "audit of the named agents", result.stdout, result.describe()
        )
        sandbox.assert_unchanged(before)


RULE = "repo/RULE.md"
SHARED_HEADING = "## Shared rules"
REVIEW_BLOCK = "## Review"
SOFTWARE_AGENT = "code-reviewer"
TEST_AGENT = "tester"
EXTRA_AGENT = "extra"


def append_to_block(sandbox: harness.Sandbox, block: str, line: str) -> None:
    """Append one rule line to the end of a block's text in RULE.md."""
    text = sandbox.read_text(RULE)
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith("## ")]
    index = next(i for i, l in enumerate(lines) if l == block)
    end = next((s for s in starts if s > index), len(lines))
    while end > index and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, line)
    sandbox.write_text(RULE, "\n".join(lines))


def add_to_block_agents(sandbox: harness.Sandbox, block: str, name: str) -> None:
    """Append an agent name to a block's `Agents:` line."""
    text = sandbox.read_text(RULE)
    lines = text.split("\n")
    index = next(i for i, l in enumerate(lines) if l == block)
    agents = next(i for i in range(index, len(lines)) if lines[i].startswith("Agents:"))
    lines[agents] = f"{lines[agents]}, {name}"
    sandbox.write_text(RULE, "\n".join(lines))


class RulesCases(harness.SandboxTestCase):
    def test_t0273_clean_tree_audits_clean(self) -> None:
        """T-0273: the checked-in tree passes the shared-rule audit."""
        result = self.sandbox().run(["sync", "audit"])
        self.assertExit(result, 0)
        self.assertNotIn("shared rule", result.stdout, result.describe())

    def test_t0274_edited_section_fails_audit_and_check(self) -> None:
        """T-0274: one changed character in a section is a hard finding."""
        sandbox = self.sandbox()
        path = f"{SOURCE_DIR}/{SOFTWARE_AGENT}.md"
        text = sandbox.read_text(path).replace(
            "Never edit source code", "Never edit the source code", 1
        )
        sandbox.write_text(path, text)
        audited = sandbox.run(["sync", "audit"])
        self.assertExit(audited, 1)
        self.assertOnStdout("shared rule: section differs", audited)
        self.assertOnStdout("blocks: Read-only, Review", audited)
        checked = sandbox.run(["sync", "check", "--all"])
        self.assertExit(checked, 1)

    def test_t0275_missing_section_in_source_or_mirror(self) -> None:
        """T-0275: a missing section is reported for the source and for a mirror."""
        sandbox = self.sandbox()
        sandbox.write_text(
            f"{SOURCE_DIR}/{TEST_AGENT}.md",
            remove_shared_section(sandbox.read_text(f"{SOURCE_DIR}/{TEST_AGENT}.md")),
        )
        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 1)
        self.assertOnStdout("shared rule: missing section", result)

        mirror_guide = self.sandbox()
        mirror = f"repo/claude/agents/{TEST_AGENT}.md"
        mirror_guide.write_text(
            mirror, remove_shared_section(mirror_guide.read_text(mirror))
        )
        result = mirror_guide.run(["sync", "audit"])
        self.assertExit(result, 1)
        self.assertOnStdout("shared rule: missing section", result)

    def test_t0276_agent_with_no_block(self) -> None:
        """T-0276: an agent named in no block is reported and blocks apply."""
        sandbox = self.sandbox()
        sandbox.write_text(
            f"{SOURCE_DIR}/{EXTRA_AGENT}.md",
            "---\ndescription: Extra agent for tests.\nmode: subagent\n---\n\n"
            "You are extra.\n",
        )
        audited = sandbox.run(["sync", "audit"])
        self.assertExit(audited, 1)
        self.assertOnStdout("shared rule: missing section", audited)
        self.assertOnStdout(EXTRA_AGENT, audited)
        applied = sandbox.run(["sync", "rules", "apply", "--all"])
        self.assertExit(applied, 2)
        self.assertOnStderr(EXTRA_AGENT, applied)

        add_to_block_agents(sandbox, "## Read-only", EXTRA_AGENT)
        one = sandbox.run(["sync", "rules", "apply", EXTRA_AGENT])
        self.assertExit(one, 0)
        self.assertIn(SHARED_HEADING, sandbox.read_text(f"{SOURCE_DIR}/{EXTRA_AGENT}.md"))
        full = sandbox.run(["sync", "rules", "apply", "--all"])
        self.assertExit(full, 0)
        self.assertExit(sandbox.run(["sync", "audit"]), 0)

    def test_t0277_unknown_agent_name_in_rule_md(self) -> None:
        """T-0277: a name with no source file exits 2 and writes nothing."""
        sandbox = self.sandbox()
        add_to_block_agents(sandbox, "## Read-only", "ghost")
        before = sandbox.snapshot()
        for argv in (["sync", "audit"], ["sync", "rules", "apply", "--all"]):
            result = sandbox.run(argv)
            self.assertExit(result, 2)
            self.assertOnStderr("ghost", result)
        sandbox.assert_unchanged(before)

    def test_t0278_malformed_rule_md(self) -> None:
        """T-0278: malformed RULE.md exits 2 naming the line and writes nothing."""
        bad_texts = [
            "## Broken\n\n- Rule with no Agents line.\n",
            "## Blank\n\nAgents: tester, hil-tester\n",
            "## Bad\n\nAgents: Code_Reviewer, tester\n\n- Rule.\n",
            "## Dup\n\nAgents: tester, tester, hil-tester\n\n- Rule.\n",
            "## Single\n\nAgents: tester\n\n- Rule.\n",
        ]
        for extra in bad_texts:
            sandbox = self.sandbox()
            sandbox.append_text(RULE, "\n" + extra)
            before = sandbox.snapshot()
            result = sandbox.run(["sync", "rules", "apply", "--all"])
            self.assertExit(result, 2)
            self.assertOnStderr("RULE.md:", result)
            sandbox.assert_unchanged(before)

    def test_t0279_rule_edit_propagates(self) -> None:
        """T-0279: a rule edit rewrites every member source and mirror."""
        sandbox = self.sandbox()
        append_to_block(sandbox, REVIEW_BLOCK, "- Never invent a finding.")
        tester_before = sandbox.read_text(f"{SOURCE_DIR}/{TEST_AGENT}.md")
        result = sandbox.run(["sync", "rules", "apply", "--all"])
        self.assertExit(result, 0)
        source = sandbox.read_text(f"{SOURCE_DIR}/{SOFTWARE_AGENT}.md")
        self.assertEqual(
            source.count("Never invent a finding."), 1, result.describe()
        )
        # The section holds both blocks in RULE.md order, the new line in Review.
        read_only = source.index("Never edit source code")
        review = source.index("Verify every finding")
        self.assertLess(read_only, review, result.describe())
        self.assertLess(review, source.index("Never invent a finding."))
        self.assertIn(
            "Never invent a finding.",
            sandbox.read_text(f"repo/claude/agents/{SOFTWARE_AGENT}.md"),
        )
        self.assertIn(
            "Never invent a finding.",
            sandbox.read_text(f"repo/codex/agents/{SOFTWARE_AGENT}.toml"),
        )
        self.assertEqual(
            sandbox.read_text(f"{SOURCE_DIR}/{TEST_AGENT}.md"), tester_before
        )
        self.assertExit(sandbox.run(["sync", "audit"]), 0)

    def test_t0280_rules_apply_is_idempotent(self) -> None:
        """T-0280: a second rules apply changes nothing and creates no mirror."""
        sandbox = self.sandbox()
        self.assertExit(sandbox.run(["sync", "rules", "apply", "--all"]), 0)
        before = sandbox.snapshot()
        second = sandbox.run(["sync", "rules", "apply", "--all"])
        self.assertExit(second, 0)
        sandbox.assert_unchanged(before)
        self.assertFalse(sandbox.exists("repo/claude/agents/build.md"))
        self.assertFalse(sandbox.exists("repo/codex/agents/plan.toml"))

    def test_t0281_rules_apply_dry_run(self) -> None:
        """T-0281: rules apply --dry-run prints a diff and writes nothing."""
        sandbox = self.sandbox()
        append_to_block(sandbox, REVIEW_BLOCK, "- Never invent a finding.")
        before = sandbox.snapshot()
        result = sandbox.run(["sync", "rules", "apply", "--all", "--dry-run"])
        self.assertExit(result, 0)
        self.assertOnStdout("Never invent a finding.", result)
        self.assertOnStdout("a/opencode/agents/", result)
        sandbox.assert_unchanged(before)

    def test_t0282_rules_apply_arguments_and_tool(self) -> None:
        """T-0282: selection errors exit 2; --tool narrows only the mirrors."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        self.assertExit(sandbox.run(["sync", "rules", "apply"]), 2)
        self.assertExit(sandbox.run(["sync", "rules", "apply", "nosuchagent"]), 2)
        self.assertExit(sandbox.run(["sync", "rules", "apply", "--all", "build"]), 2)
        sandbox.assert_unchanged(before)
        append_to_block(sandbox, REVIEW_BLOCK, "- Never invent a finding.")
        codex_before = sandbox.read_text(f"repo/codex/agents/{SOFTWARE_AGENT}.toml")
        result = sandbox.run(
            ["sync", "rules", "apply", "--all", "--tool", "claude"]
        )
        self.assertExit(result, 0)
        self.assertIn(
            "Never invent a finding.",
            sandbox.read_text(f"repo/claude/agents/{SOFTWARE_AGENT}.md"),
        )
        self.assertEqual(
            sandbox.read_text(f"repo/codex/agents/{SOFTWARE_AGENT}.toml"),
            codex_before,
        )

    def test_t0283_section_moved_or_duplicated(self) -> None:
        """T-0283: a section not last or repeated differs; apply fixes it."""
        sandbox = self.sandbox()
        path = "repo/opencode/agents/challenger.md"
        text = sandbox.read_text(path)
        marker = f"\n{SHARED_HEADING}\n"
        index = text.index(marker)
        section = text[index:]
        body = text[:index]
        guardrails = body.index("\n## Guardrails")
        moved = body[:guardrails] + section + body[guardrails:] + section
        sandbox.write_text(path, moved)
        audited = sandbox.run(["sync", "audit"])
        self.assertExit(audited, 1)
        self.assertOnStdout("shared rule: section differs", audited)
        self.assertExit(sandbox.run(["sync", "rules", "apply", "--all"]), 0)
        self.assertExit(sandbox.run(["sync", "audit"]), 0)
        fixed = sandbox.read_text(path)
        self.assertEqual(fixed.split("\n").count(SHARED_HEADING), 1)
        self.assertIn("## Guardrails", fixed)
        self.assertLess(fixed.index("## Guardrails"), fixed.index(SHARED_HEADING))

    def test_t0284_setup_dry_run_rewrites(self) -> None:
        """T-0284: setup.sh rewrites --dry-run before rules apply."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        first = sandbox.run(["setup", "--dry-run", "sync", "rules", "apply", "--all"])
        second = sandbox.run(["setup", "sync", "--dry-run", "rules", "apply", "--all"])
        self.assertExit(first, 0)
        self.assertExit(second, 0)
        self.assertEqual(first.stdout, second.stdout)
        sandbox.assert_unchanged(before)
        missing = sandbox.run(["setup", "--dry-run", "sync", "rules"])
        self.assertExit(missing, 2)
        plain = sandbox.run(["setup", "sync", "rules", "apply", "--all"])
        self.assertExit(plain, 0)

    def test_t0285_failed_compose_writes_nothing(self) -> None:
        """T-0285: a codex body that cannot round-trip aborts before any write."""
        sandbox = self.sandbox()
        append_to_block(sandbox, REVIEW_BLOCK, "- Never invent a finding.")
        path = f"{SOURCE_DIR}/{TEST_AGENT}.md"
        text = sandbox.read_text(path).replace(
            f"\n{SHARED_HEADING}\n", '\nTriple: """\n\n' + SHARED_HEADING + "\n"
        )
        sandbox.write_text(path, text)
        before = sandbox.snapshot()
        result = sandbox.run(["sync", "rules", "apply", "--all"])
        self.assertExit(result, 2)
        self.assertOnStderr(f"codex/agents/{TEST_AGENT}.toml", result)
        sandbox.assert_unchanged(before)
