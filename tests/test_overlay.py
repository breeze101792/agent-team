"""Cases L — custom overlay (T-0200…T-0217), and overlay host profiles
(T-0231…T-0237, T-0245…T-0249)."""

from __future__ import annotations

import json
import os
import tomllib

from tests import fixtures, harness

OPENCODE_TARGET = fixtures.OPENCODE_TARGET
OPENCODE_SKILLS = fixtures.OPENCODE_SKILLS
CLAUDE_TARGET = fixtures.CLAUDE_TARGET
CLAUDE_AGENTSMD = fixtures.CLAUDE_AGENTSMD
CLAUDE_SKILLS = fixtures.CLAUDE_SKILLS
CODEX_TARGET = fixtures.CODEX_TARGET
CODEX_SKILLS = fixtures.CODEX_SKILLS
CODEX_SOURCE = fixtures.CODEX_SOURCE
CODEX_DIR = fixtures.CODEX_DIR
CLAUDE_DIR = fixtures.CLAUDE_DIR
BACKUP_SUFFIX = fixtures.BACKUP_SUFFIX
OLLAMA_LOG = fixtures.OLLAMA_LOG
HOST = fixtures.HOST_NAME

CUSTOM_DIR = "custom_llm"
CUSTOM_PROMPT = f"{CUSTOM_DIR}/AGENTS.md"
CUSTOM_SKILLS = f"{CUSTOM_DIR}/skills"
OPENCODE_LOCAL = "home/.config/opencode/LOCAL.md"
CLAUDE_LOCAL = "home/.claude/LOCAL.md"
OPENCODE_INSTRUCTION = "~/.config/opencode/LOCAL.md"
CLAUDE_IMPORT = "@~/.claude/LOCAL.md"
OVERLAY_TEXT = "HOST-NOTE"
ELSEWHERE = "home/elsewhere.md"
ELSEWHERE_BODY = "elsewhere\n"
SKILL_BODY = "# skill\n"
GENERAL_KEY = "developer_instructions"
CODEX_SKILL_ONE = "codex/skills/one"
SHARED_SKILL_ONE = "repo/skills/core/one"

# Overlay host profiles (IF-0005, ADR-0008).
OVERLAY_HOSTS = f"{CUSTOM_DIR}/hosts"
OVERLAY_FIXTURE = f"{OVERLAY_HOSTS}/{HOST}.jsonc"
OVERLAY_SOLO = f"{OVERLAY_HOSTS}/solo.jsonc"
OVERLAY_PROVIDER = "overlay-probe"
OVERLAY_MODEL = "overlay-model-x"
OVERLAY_TOKEN = "overlay-token"
OVERLAY_URL = "http://127.0.0.1:18082"
REPO_FIXTURE = fixtures.HOST_PROFILE
REPO_OTHER = f"repo/hosts/{fixtures.OTHER_HOST_NAME}.jsonc"
REPO_OTHER_PROVIDER = fixtures.OTHER_PROVIDER
OTHER_GATEWAY = "other-gateway"
SOLO = "solo"
OVERLAY_MODEL_FROM = f"Model note: {OVERLAY_MODEL} is available.\n"
HOST_MODEL_FROM = f"Model note: {fixtures.HOST_MODEL} is available.\n"
OVERLAY_SOURCE = "repo/opencode/agents/code-reviewer.md"
HOST_MODEL_SOURCE = "repo/opencode/agents/debugger.md"
STATE_FILE = "repo/.ui-state"
PLAN_PREFIX = "bash"
PLAN_SCRIPT = "repo/setup.sh"
UI_HOST_FLAG = "--host"
A_PLUS_PROFILE = "a+b.jsonc"


def overlay_skill(sandbox: harness.Sandbox, name: str) -> None:
    """Create one overlay skill directory with the minimum SKILL.md."""
    sandbox.write_text(f"{CUSTOM_SKILLS}/{name}/SKILL.md", SKILL_BODY)


def codex_developer(sandbox: harness.Sandbox) -> str:
    """The `developer_instructions` value of the installed Codex target."""
    document = tomllib.loads(sandbox.read_text(CODEX_TARGET))
    return document[GENERAL_KEY]


def general_developer(sandbox: harness.Sandbox) -> str:
    """The `developer_instructions` value of the general Codex source."""
    document = tomllib.loads(sandbox.read_text(CODEX_SOURCE))
    return document[GENERAL_KEY]


def opencode_instructions(sandbox: harness.Sandbox) -> list[str]:
    """The `instructions` list of the installed opencode target."""
    text = sandbox.read_text(OPENCODE_TARGET)
    return json.loads(text.split("\n", 1)[1])["instructions"]


def custom_link(sandbox: harness.Sandbox, name: str) -> str:
    """The absolute source an overlay link in the sandbox points at."""
    return f"{sandbox.root}/{CUSTOM_DIR}/{name}"


def overlay_profile(
    provider: str = OVERLAY_PROVIDER,
    model: str = OVERLAY_MODEL,
    pull: tuple[str, ...] = (),
) -> str:
    """A minimal valid host profile whose provider marks the overlay copy."""
    profile: dict = {
        "opencode": {
            "model": f"{provider}/{model}",
            "provider": {
                provider: {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "Overlay profile",
                    "options": {"baseURL": f"{OVERLAY_URL}/v1"},
                    "models": {model: {"name": model}},
                }
            },
        },
        "claude": {
            "env": {
                "ANTHROPIC_AUTH_TOKEN": OVERLAY_TOKEN,
                "ANTHROPIC_BASE_URL": OVERLAY_URL,
            }
        },
        "codex": {
            "model": model,
            "model_provider": f"{provider}-gateway",
            "model_providers": {
                f"{provider}-gateway": {
                    "name": "Overlay gateway",
                    "base_url": f"{OVERLAY_URL}/v1",
                    "wire_api": "responses",
                }
            },
        },
    }
    if pull:
        profile["pull"] = list(pull)
    return json.dumps(profile, indent=2) + "\n"


def opencode_config(sandbox: harness.Sandbox) -> dict:
    """The installed opencode target's JSON document (after its marker line)."""
    return json.loads(sandbox.read_text(OPENCODE_TARGET).split("\n", 1)[1])


def marker_line(label: str) -> str:
    """The opencode marker line a profile label produces."""
    return (
        f"{fixtures.OPENCODE_MARKER} from opencode/opencode.jsonc + {label}"
        " — do not edit"
    )


def plan_words(
    sandbox: harness.Sandbox, result: harness.RunResult
) -> list[list[str]]:
    """The plan lines with the `bash <repo>/setup.sh` head dropped."""
    expected = os.path.realpath(sandbox.path(PLAN_SCRIPT))
    plans: list[list[str]] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        words = line.split()
        if words[0] != PLAN_PREFIX or os.path.realpath(words[1]) != expected:
            raise AssertionError(f"not a plan line into the sandbox: {line!r}")
        plans.append(words[2:])
    return plans


class OverlayCases(harness.SandboxTestCase):
    def test_t0200_no_overlay_changes_nothing(self) -> None:
        """T-0200: link creates the empty overlay; no prompt or skill is linked."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        dry = sandbox.run(["setup", "link", "opencode,claude,codex",
                           "--host", HOST, "--dry-run"])
        self.assertExit(dry, 0)
        self.assertOnStdout("Would create custom overlay", dry)
        sandbox.assert_unchanged(before)
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertExists(sandbox, f"{CUSTOM_DIR}/skills", result)
        self.assertMissing(sandbox, CUSTOM_PROMPT, result)
        self.assertMissing(sandbox, OPENCODE_LOCAL, result)
        self.assertMissing(sandbox, CLAUDE_LOCAL, result)
        self.assertEqual(codex_developer(sandbox), general_developer(sandbox))

    def test_t0201_default_overlay_links_prompt_and_skills(self) -> None:
        """T-0201: the sibling custom_llm links prompt and skills into all tools."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        overlay_skill(sandbox, "two")
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.readlink(OPENCODE_LOCAL), custom_link(sandbox, "AGENTS.md")
        )
        self.assertEqual(
            sandbox.readlink(CLAUDE_LOCAL), custom_link(sandbox, "AGENTS.md")
        )
        for skills in (OPENCODE_SKILLS, CLAUDE_SKILLS, CODEX_SKILLS):
            for name in ("one", "two"):
                self.assertEqual(
                    sandbox.readlink(f"{skills}/{name}"),
                    custom_link(sandbox, f"skills/{name}"),
                    result.describe(),
                )

    def test_t0202_environment_overrides_the_folder(self) -> None:
        """T-0202: CUSTOM_LLM_DIR replaces the sibling default for link and Codex."""
        sandbox = self.sandbox()
        real = sandbox.root / "overlay-real"
        elsewhere = sandbox.root / "elsewhere"
        sandbox.write_text("overlay-real/AGENTS.md", "ELSE\n")
        sandbox.symlink("elsewhere", str(real))
        result = sandbox.run(
            ["setup", "link", "opencode,codex", "--host", HOST],
            env={"CUSTOM_LLM_DIR": str(elsewhere)},
        )
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.readlink(OPENCODE_LOCAL), str(real / "AGENTS.md")
        )
        self.assertNotIn("..", sandbox.readlink(OPENCODE_LOCAL))
        self.assertTrue(codex_developer(sandbox).endswith("ELSE"))

        # The overlay is reached through a symlink; removing its prompt must
        # still remove the link that points into the real folder.
        sandbox.remove("overlay-real/AGENTS.md")
        stale = sandbox.run(
            ["setup", "link", "opencode", "--host", HOST],
            env={"CUSTOM_LLM_DIR": str(elsewhere)},
        )
        self.assertExit(stale, 0)
        self.assertMissing(sandbox, OPENCODE_LOCAL, stale)

    def test_t0203_hooks_and_codex_text(self) -> None:
        """T-0203: both include hooks exist and Codex carries the overlay text."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertIn(OPENCODE_INSTRUCTION, opencode_instructions(sandbox))
        claude = sandbox.read_text(CLAUDE_AGENTSMD).rstrip().splitlines()
        self.assertEqual(claude[-1], CLAUDE_IMPORT)
        self.assertEqual(
            codex_developer(sandbox),
            f"{general_developer(sandbox)}\n\n{OVERLAY_TEXT}",
        )

    def test_t0204_skills_without_prompt(self) -> None:
        """T-0204: skills link while AGENTS.md is absent; no prompt link is made."""
        sandbox = self.sandbox()
        overlay_skill(sandbox, "one")
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertMissing(sandbox, OPENCODE_LOCAL, result)
        self.assertMissing(sandbox, CLAUDE_LOCAL, result)
        for skills in (OPENCODE_SKILLS, CLAUDE_SKILLS, CODEX_SKILLS):
            self.assertEqual(
                sandbox.readlink(f"{skills}/one"),
                custom_link(sandbox, "skills/one"),
            )
        self.assertEqual(codex_developer(sandbox), general_developer(sandbox))

    def test_t0205_group_filter_does_not_touch_overlay_skills(self) -> None:
        """T-0205: --group filters repo members only; overlay skills always link."""
        sandbox = self.sandbox()
        overlay_skill(sandbox, "one")
        result = sandbox.run(["setup", "link", "--group", "core",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.readlink(f"{OPENCODE_SKILLS}/one"),
            custom_link(sandbox, "skills/one"),
        )
        self.assertMissing(sandbox, f"{OPENCODE_SKILLS}/webapp-design", result)

        # A later group-selected run must keep the overlay links: they are not
        # members of any repo group.
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        full = sandbox.run(["setup", "link", "--host", HOST])
        self.assertExit(full, 0)
        narrowed = sandbox.run(["setup", "link", "--group", "core",
                                "--host", HOST])
        self.assertExit(narrowed, 0)
        self.assertEqual(
            sandbox.readlink(OPENCODE_LOCAL), custom_link(sandbox, "AGENTS.md")
        )
        self.assertEqual(
            sandbox.readlink(f"{OPENCODE_SKILLS}/one"),
            custom_link(sandbox, "skills/one"),
        )

        other = self.sandbox()
        other.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(other, "one")
        result = other.run(["setup", "link", "claude", "--host", HOST],
                           env={"SKILL_GROUP": "web"})
        self.assertExit(result, 0)
        self.assertEqual(
            other.readlink(f"{CLAUDE_SKILLS}/one"),
            custom_link(other, "skills/one"),
        )
        self.assertMissing(other, f"{CLAUDE_SKILLS}/staffing", result)
        self.assertExists(other, f"{CLAUDE_SKILLS}/webapp-design", result)

    def test_t0206_name_collision_stops_the_run(self) -> None:
        """T-0206: a shared or Codex-own name collides; nothing is linked."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        overlay_skill(sandbox, "staffing")
        result = sandbox.run(["setup", "link", "opencode,codex",
                              "--host", HOST])
        self.assertExit(result, 1)
        self.assertOnStderr("Custom skill name collision: staffing", result)
        self.assertMissing(sandbox, f"{OPENCODE_SKILLS}/one", result)

        own = self.sandbox()
        overlay_skill(own, "one")
        overlay_skill(own, "design")
        result = own.run(["setup", "link", "codex", "--host", HOST])
        self.assertExit(result, 1)
        self.assertOnStderr("Custom skill name collision: design", result)
        self.assertMissing(own, f"{CODEX_SKILLS}/one", result)

    def test_t0207_stale_overlay_links_are_removed(self) -> None:
        """T-0207: removed sources lose their links; foreign entries stay."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        overlay_skill(sandbox, "two")
        first = sandbox.run(["setup", "link", "opencode,claude,codex",
                             "--host", HOST])
        self.assertExit(first, 0)
        sandbox.remove(f"{CUSTOM_SKILLS}/two")
        sandbox.remove(CUSTOM_PROMPT)
        sandbox.symlink(f"{CLAUDE_SKILLS}/mine.md", str(sandbox.path(ELSEWHERE)))
        sandbox.write_text(f"{CLAUDE_SKILLS}/note/keep.txt", "keep\n")
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        self.assertMissing(sandbox, OPENCODE_LOCAL, result)
        self.assertMissing(sandbox, CLAUDE_LOCAL, result)
        for skills in (OPENCODE_SKILLS, CLAUDE_SKILLS, CODEX_SKILLS):
            self.assertMissing(sandbox, f"{skills}/two", result)
            self.assertEqual(
                sandbox.readlink(f"{skills}/one"),
                custom_link(sandbox, "skills/one"),
            )
        self.assertTrue(sandbox.exists(f"{CLAUDE_SKILLS}/mine.md"))
        self.assertTrue(sandbox.exists(f"{CLAUDE_SKILLS}/note/keep.txt"))

    def test_t0208_replacement_rules_at_custom_destinations(self) -> None:
        """T-0208: a real entry is backed up; a foreign symlink is replaced."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        sandbox.write_text(ELSEWHERE, ELSEWHERE_BODY)
        sandbox.write_text(f"{CLAUDE_SKILLS}/one", "real\n")
        sandbox.symlink(CLAUDE_LOCAL, str(sandbox.path(ELSEWHERE)))
        result = sandbox.run(["setup", "link", "claude", "--host", HOST])
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.read_text(f"{CLAUDE_SKILLS}/one{BACKUP_SUFFIX}"), "real\n"
        )
        self.assertEqual(
            sandbox.readlink(f"{CLAUDE_SKILLS}/one"),
            custom_link(sandbox, "skills/one"),
        )
        self.assertEqual(
            sandbox.readlink(CLAUDE_LOCAL), custom_link(sandbox, "AGENTS.md")
        )
        self.assertEqual(sandbox.read_text(ELSEWHERE), ELSEWHERE_BODY)
        self.assertFalse(sandbox.exists(f"{CLAUDE_LOCAL}{BACKUP_SUFFIX}"))

    def test_t0209_dry_run_and_idempotence(self) -> None:
        """T-0209: --dry-run writes nothing; a second link changes nothing."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        before = sandbox.snapshot()
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST, "--dry-run"])
        self.assertExit(result, 0)
        self.assertOnStdout(
            f"Would link (opencode): {sandbox.path(OPENCODE_LOCAL)}", result
        )
        self.assertOnStdout(str(sandbox.path(f"{CUSTOM_SKILLS}/one")), result)
        sandbox.assert_unchanged(before)
        first = sandbox.run(["setup", "link", "opencode,claude,codex",
                             "--host", HOST])
        self.assertExit(first, 0)
        sandbox.remove(f"{CUSTOM_SKILLS}/one")
        sandbox.remove(CUSTOM_PROMPT)
        stale = sandbox.snapshot()
        removal = sandbox.run(["setup", "link", "opencode,claude,codex",
                               "--host", HOST, "--dry-run"])
        self.assertExit(removal, 0)
        self.assertOnStdout(
            f"Would remove: {sandbox.path(OPENCODE_LOCAL)}", removal
        )
        self.assertOnStdout(
            f"Would remove: {sandbox.path(f'{OPENCODE_SKILLS}/one')}", removal
        )
        sandbox.assert_unchanged(stale)
        restored = sandbox.run(["setup", "link", "opencode,claude,codex",
                                "--host", HOST])
        self.assertExit(restored, 0)
        settled = sandbox.snapshot()
        result = sandbox.run(["setup", "link", "opencode,claude,codex",
                              "--host", HOST])
        self.assertExit(result, 0)
        sandbox.assert_unchanged(settled)

    def test_t0210_codex_drift_includes_the_overlay(self) -> None:
        """T-0210: editing AGENTS.md drifts the Codex target only."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, "NOTE-A\n")
        first = sandbox.run(["setup", "render", "--host", HOST])
        self.assertExit(first, 0)
        self.assertIn("NOTE-A", codex_developer(sandbox))
        sandbox.write_text(CUSTOM_PROMPT, "NOTE-A\nNOTE-B\n")
        before = sandbox.snapshot()
        check = sandbox.run(["setup", "render", "--host", HOST, "--check"])
        self.assertExit(check, 1)
        self.assertOnStdout("NOTE-B", check)
        sandbox.assert_unchanged(before)
        dry = sandbox.run(["setup", "render", "--host", HOST, "--dry-run"])
        self.assertExit(dry, 0)
        self.assertOnStdout("NOTE-B", dry)
        sandbox.assert_unchanged(before)
        install = sandbox.run(["setup", "render", "--host", HOST])
        self.assertExit(install, 0)
        text = codex_developer(sandbox)
        self.assertIn("NOTE-A", text)
        self.assertIn("NOTE-B", text)

    def test_t0211_renderer_uses_custom_dir_and_env(self) -> None:
        """T-0211: --custom-dir wins over CUSTOM_LLM_DIR for the Codex append."""
        sandbox = self.sandbox()
        first_dir = sandbox.root / "a"
        second_dir = sandbox.root / "b"
        sandbox.write_text("a/AGENTS.md", "AAA\n")
        sandbox.write_text("b/AGENTS.md", "BBB\n")
        result = sandbox.run(
            ["render", "--host", HOST, "--custom-dir", str(first_dir),
             "codex"],
            env={"CUSTOM_LLM_DIR": str(second_dir)},
        )
        self.assertExit(result, 0)
        text = codex_developer(sandbox)
        self.assertIn("AAA", text)
        self.assertNotIn("BBB", text)

        other = self.sandbox()
        other.write_text("a/AGENTS.md", "AAA\n")
        other.write_text("b/AGENTS.md", "BBB\n")
        result = other.run(
            ["render", "--host", HOST, "codex"],
            env={"CUSTOM_LLM_DIR": str(other.root / "b")},
        )
        self.assertExit(result, 0)
        text = codex_developer(other)
        self.assertIn("BBB", text)
        self.assertNotIn("AAA", text)

    def test_t0212_all_links_the_overlay_for_the_default_tool(self) -> None:
        """T-0212: `all` runs link, which links the overlay for opencode."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, OVERLAY_TEXT + "\n")
        overlay_skill(sandbox, "one")
        result = sandbox.run(["setup", "all", "--host", HOST],
                             env={"FAKE_OLLAMA_LOG": OLLAMA_LOG})
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.readlink(OPENCODE_LOCAL), custom_link(sandbox, "AGENTS.md")
        )
        self.assertEqual(
            sandbox.readlink(f"{OPENCODE_SKILLS}/one"),
            custom_link(sandbox, "skills/one"),
        )
        self.assertMissing(sandbox, CLAUDE_DIR, result)
        self.assertMissing(sandbox, CODEX_DIR, result)

    def test_t0213_overlay_text_is_not_expanded(self) -> None:
        """T-0213: ${NAME} in the overlay stays literal."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_PROMPT, "${NOT_SET_ANYWHERE}\n")
        result = sandbox.run(["render", "--host", HOST, "codex"])
        self.assertExit(result, 0)
        self.assertIn("${NOT_SET_ANYWHERE}", codex_developer(sandbox))

    def test_t0214_codex_encodes_any_overlay_content(self) -> None:
        """T-0214: quotes, backslashes, and newlines stay valid TOML."""
        sandbox = self.sandbox()
        first = sandbox.run(["render", "--host", HOST, "codex"])
        self.assertExit(first, 0)
        general = general_developer(sandbox)
        overlay = 'line "one"\nback\\slash\nlast line'
        sandbox.write_text(CUSTOM_PROMPT, overlay + "\n")
        result = sandbox.run(["render", "--host", HOST, "codex"])
        self.assertExit(result, 0)
        self.assertEqual(
            codex_developer(sandbox), f"{general}\n\n{overlay}"
        )
        check = sandbox.run(["render", "--host", HOST, "--check", "codex"])
        self.assertExit(check, 0)

    def test_t0215_no_link_without_agents_md_leaves_entries(self) -> None:
        """T-0215: with no AGENTS.md, existing entries at LOCAL.md are untouched."""
        sandbox = self.sandbox()
        sandbox.write_text(CLAUDE_LOCAL, "real\n")
        sandbox.write_text(ELSEWHERE, ELSEWHERE_BODY)
        sandbox.symlink(OPENCODE_LOCAL, str(sandbox.path(ELSEWHERE)))
        before = sandbox.snapshot()
        result = sandbox.run(["setup", "link", "opencode,claude",
                              "--host", HOST])
        self.assertExit(result, 0)
        for path in (OPENCODE_LOCAL, CLAUDE_LOCAL):
            sandbox.assert_unchanged(before, within=path)
        self.assertFalse(sandbox.exists(f"{CLAUDE_LOCAL}{BACKUP_SUFFIX}"))

    def test_t0217_overlay_path_must_be_a_directory(self) -> None:
        """T-0217: a plain file at the overlay path is refused, not overwritten."""
        sandbox = self.sandbox()
        sandbox.write_text(CUSTOM_DIR, "not a folder\n")
        result = sandbox.run(["setup", "link", "opencode", "--host", HOST])
        self.assertExit(result, 1)
        self.assertOnStderr("Custom overlay is not a directory:", result)
        self.assertEqual(sandbox.read_text(CUSTOM_DIR), "not a folder\n")

    def test_t0216_overlay_name_collision_writes_nothing(self) -> None:
        """T-0216: a later repo skill with an overlay name stops the next run."""
        sandbox = self.sandbox()
        overlay_skill(sandbox, "one")
        first = sandbox.run(["setup", "link", "opencode", "--host", HOST])
        self.assertExit(first, 0)
        sandbox.write_text(f"{SHARED_SKILL_ONE}/SKILL.md", SKILL_BODY)
        before = sandbox.snapshot()
        result = sandbox.run(["setup", "link", "opencode", "--host", HOST])
        self.assertExit(result, 1)
        self.assertOnStderr("Custom skill name collision: one", result)
        sandbox.assert_unchanged(before)
        self.assertEqual(
            sandbox.readlink(f"{OPENCODE_SKILLS}/one"),
            custom_link(sandbox, "skills/one"),
        )
        self.assertFalse(
            sandbox.exists(f"{OPENCODE_SKILLS}/one{BACKUP_SUFFIX}")
        )


class HostProfileCases(harness.SandboxTestCase):
    """Cases N — overlay host profiles (T-0231…T-0237, T-0245…T-0249)."""

    def test_t0231_a_bare_name_selects_the_repo_profile(self) -> None:
        """T-0231: a bare name picks the repo profile; the overlay copy needs its path."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_FIXTURE, overlay_profile())
        overlay = os.path.realpath(sandbox.path(OVERLAY_FIXTURE))

        result = sandbox.run(["setup", "render", "--host", HOST])
        self.assertExit(result, 0)
        composed = opencode_config(sandbox)
        self.assertIn(
            fixtures.HOST_PROVIDER, composed["provider"], result.describe()
        )
        self.assertNotIn(OVERLAY_PROVIDER, composed["provider"], result.describe())
        first = sandbox.read_text(OPENCODE_TARGET).split("\n", 1)[0]
        self.assertEqual(
            first, marker_line(f"hosts/{HOST}.jsonc"), result.describe()
        )

        check = sandbox.run(["setup", "render", "--host", HOST, "--check"])
        self.assertExit(check, 0)
        self.assertOnStdout("up to date", check)

        by_path = sandbox.run(["setup", "render", "--host", overlay])
        self.assertExit(by_path, 0)
        composed = opencode_config(sandbox)
        self.assertIn(OVERLAY_PROVIDER, composed["provider"], by_path.describe())
        self.assertNotIn(
            fixtures.HOST_PROVIDER, composed["provider"], by_path.describe()
        )
        first = sandbox.read_text(OPENCODE_TARGET).split("\n", 1)[0]
        self.assertEqual(first, marker_line(overlay), by_path.describe())

    def test_t0232_overlay_only_name_matches_its_absolute_path(self) -> None:
        """T-0232: an overlay-only bare name renders the same bytes as its path."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile())
        overlay = os.path.realpath(sandbox.path(OVERLAY_SOLO))

        result = sandbox.run(["setup", "render", "--host", SOLO])
        self.assertExit(result, 0)
        composed = opencode_config(sandbox)
        self.assertIn(OVERLAY_PROVIDER, composed["provider"], result.describe())
        first = sandbox.read_text(OPENCODE_TARGET).split("\n", 1)[0]
        self.assertEqual(first, marker_line(overlay), result.describe())

        check = sandbox.run(["setup", "render", "--host", overlay, "--check"])
        self.assertExit(check, 0)
        self.assertOnStdout("up to date", check)

    def test_t0233_bad_host_specs_exit_1_and_write_nothing(self) -> None:
        """T-0233: overlay-only name works; missing, relative, and absent specs fail."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile())

        solo = sandbox.run(["setup", "render", "--host", SOLO])
        self.assertExit(solo, 0)
        before = sandbox.snapshot()

        ghost = sandbox.run(["setup", "render", "--host", "ghost"])
        self.assertExit(ghost, 1)
        self.assertOnStderr("Unknown host: ghost (", ghost)
        overlay_guess = os.path.realpath(
            sandbox.path(f"{OVERLAY_HOSTS}/ghost.jsonc")
        )
        repo_guess = os.path.realpath(sandbox.path("repo/hosts/ghost.jsonc"))
        self.assertOnStderr(overlay_guess, ghost)
        self.assertOnStderr(repo_guess, ghost)
        sandbox.assert_unchanged(before)

        relative = sandbox.run(
            ["setup", "render", "--host", f"hosts/{SOLO}.jsonc"]
        )
        self.assertExit(relative, 1)
        self.assertOnStderr(
            "host spec must be a bare name or an absolute path", relative
        )
        sandbox.assert_unchanged(before)

        missing = sandbox.run(
            ["setup", "render", "--host", "/no/such/profile.jsonc"]
        )
        self.assertExit(missing, 1)
        self.assertOnStderr("Unknown host: /no/such/profile.jsonc", missing)
        sandbox.assert_unchanged(before)

    def test_t0234_pull_resolves_repo_first_and_overlay_by_path(self) -> None:
        """T-0234: `pull --host solo` uses the repo copy; its path picks the overlay."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile(pull=("m-overlay",)))
        sandbox.write_text(
            f"repo/hosts/{SOLO}.jsonc", overlay_profile(pull=("m-repo",))
        )
        overlay = os.path.realpath(sandbox.path(OVERLAY_SOLO))
        repo = os.path.realpath(sandbox.path(f"repo/hosts/{SOLO}.jsonc"))
        log = str(sandbox.path(fixtures.OLLAMA_LOG))
        before = sandbox.snapshot()

        dry = sandbox.run(
            ["setup", "pull", "--host", SOLO, "--dry-run"],
            env={"FAKE_OLLAMA_LOG": log},
        )
        self.assertExit(dry, 0)
        self.assertOnStdout("Would pull: m-repo", dry)
        self.assertOnStdout(repo, dry)
        self.assertMissing(sandbox, fixtures.OLLAMA_LOG, dry)
        sandbox.assert_unchanged(before)

        result = sandbox.run(
            ["setup", "pull", "--host", SOLO], env={"FAKE_OLLAMA_LOG": log}
        )
        self.assertExit(result, 0)
        self.assertEqual(
            sandbox.read_text(fixtures.OLLAMA_LOG).splitlines(),
            ["pull m-repo"],
            result.describe(),
        )
        self.assertOnStdout(repo, result)

        by_path = sandbox.run(
            ["setup", "pull", "--host", overlay], env={"FAKE_OLLAMA_LOG": log}
        )
        self.assertExit(by_path, 0)
        self.assertEqual(
            sandbox.read_text(fixtures.OLLAMA_LOG).splitlines(),
            ["pull m-repo", "pull m-overlay"],
            by_path.describe(),
        )
        self.assertOnStdout(overlay, by_path)

    def test_t0235_list_hosts_prints_origins_and_specs_in_order(self) -> None:
        """T-0235: list-hosts prints overlay first on a same-name clash, sorted by stem."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_FIXTURE, overlay_profile())
        sandbox.write_text(OVERLAY_SOLO, overlay_profile())
        before = sandbox.snapshot()
        expected = [
            f"custom_llm  {os.path.realpath(sandbox.path(OVERLAY_FIXTURE))}",
            f"repo  {HOST}",
            f"repo  {fixtures.OTHER_HOST_NAME}",
            f"custom_llm  {SOLO}",
        ]

        result = sandbox.run(["setup", "list-hosts"])
        self.assertExit(result, 0)
        self.assertEqual(result.stdout.splitlines(), expected, result.describe())
        self.assertEqual(
            result.stdout,
            "".join(f"{line}\n" for line in expected),
            result.describe(),
        )
        sandbox.assert_unchanged(before)

        flagged = sandbox.run(
            ["setup", "list-hosts", "--host", "ghost",
             "--group", "web", "--dry-run"]
        )
        self.assertExit(flagged, 0)
        self.assertEqual(flagged.stdout, result.stdout, flagged.describe())
        sandbox.assert_unchanged(before)

        plain = self.sandbox()
        plain_before = plain.snapshot()
        second = plain.run(["setup", "list-hosts"])
        self.assertExit(second, 0)
        self.assertEqual(
            second.stdout.splitlines(),
            [f"repo  {HOST}", f"repo  {fixtures.OTHER_HOST_NAME}"],
            second.describe(),
        )
        plain.assert_unchanged(plain_before)

    def test_t0236_the_same_file_renders_identically_by_name_or_path(self) -> None:
        """T-0236: bare name and absolute path render the same bytes; guard hints at path."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile())
        absolute = os.path.realpath(sandbox.path(OVERLAY_SOLO))

        first = sandbox.run(["setup", "render", "--host", SOLO])
        self.assertExit(first, 0)
        targets = {
            target: sandbox.read_text(target) for target in fixtures.TARGETS
        }

        second = sandbox.run(["setup", "render", "--host", absolute])
        self.assertExit(second, 0)
        for target in fixtures.TARGETS:
            self.assertEqual(
                sandbox.read_text(target), targets[target], second.describe()
            )

        for spec in (SOLO, absolute):
            check = sandbox.run(["setup", "render", "--host", spec, "--check"])
            self.assertExit(check, 0)

        before = sandbox.snapshot()
        hostless = sandbox.run(["setup", "render"])
        self.assertExit(hostless, 2)
        self.assertOnStderr(absolute, hostless)
        self.assertOnStderr(f"--host {absolute}", hostless)
        sandbox.assert_unchanged(before)

        hinted = sandbox.run(["setup", "render", "--host", absolute])
        self.assertExit(hinted, 0)
        for target in fixtures.TARGETS:
            self.assertEqual(
                sandbox.read_text(target), targets[target], hinted.describe()
            )

    def test_t0237_audit_reads_overlay_and_shadowed_repo_profiles(self) -> None:
        """T-0237: the audit flags both profiles' model IDs, then only the repo one."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_FIXTURE, overlay_profile())
        sandbox.append_text(OVERLAY_SOURCE, "\n" + OVERLAY_MODEL_FROM)
        sandbox.append_text(HOST_MODEL_SOURCE, "\n" + HOST_MODEL_FROM)

        result = sandbox.run(["sync", "audit"])
        self.assertExit(result, 1)
        self.assertOnStdout(
            f"model: {OVERLAY_MODEL} is a host model ID", result
        )
        self.assertOnStdout(
            f"model: {fixtures.HOST_MODEL} is a host model ID", result
        )

        sandbox.remove(OVERLAY_HOSTS)
        second = sandbox.run(["sync", "audit"])
        self.assertExit(second, 1)
        self.assertOnStdout(
            f"model: {fixtures.HOST_MODEL} is a host model ID", second
        )
        self.assertNotIn(
            f"model: {OVERLAY_MODEL} is a host model ID",
            second.stdout,
            second.describe(),
        )

    def test_t0245_renderer_resolves_specs_and_errors_on_bad_ones(self) -> None:
        """T-0245: the renderer CLI takes bare names and absolute paths, rejects relative."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile())

        solo = sandbox.run(["render", "--host", SOLO, "codex"])
        self.assertExit(solo, 0)
        codex = tomllib.loads(sandbox.read_text(CODEX_TARGET))
        self.assertIn(
            f"{OVERLAY_PROVIDER}-gateway", codex["model_providers"], solo.describe()
        )
        self.assertNotIn("fixture-gateway", codex["model_providers"], solo.describe())

        repo_other = os.path.realpath(sandbox.path(REPO_OTHER))
        other = sandbox.run(["render", "--host", repo_other, "codex"])
        self.assertExit(other, 0)
        codex = tomllib.loads(sandbox.read_text(CODEX_TARGET))
        self.assertIn(OTHER_GATEWAY, codex["model_providers"], other.describe())

        before = sandbox.snapshot()
        relative = sandbox.run(
            ["render", "--host", f"hosts/{SOLO}.jsonc", "codex"]
        )
        self.assertExit(relative, 2)
        self.assertOnStderr(
            "host spec must be a bare name or an absolute path", relative
        )
        sandbox.assert_unchanged(before)

        missing = sandbox.run(
            ["render", "--host", "/no/such.jsonc", "codex"]
        )
        self.assertExit(missing, 2)
        self.assertOnStderr("no such host profile", missing)
        self.assertOnStderr("/no/such.jsonc", missing)
        sandbox.assert_unchanged(before)

    def test_t0246_link_and_all_resolve_host_specs_with_the_overlay(self) -> None:
        """T-0246: link by flag and HOST_PROFILE uses the overlay; all by path uses repo."""
        sandbox = self.sandbox()
        sandbox.write_text(OVERLAY_SOLO, overlay_profile(pull=("m-overlay",)))
        other = sandbox.read_text(REPO_OTHER)
        sandbox.write_text(
            REPO_OTHER,
            other.replace("{\n", '{\n  "pull": ["other-model:latest"],\n', 1),
        )

        first = sandbox.run(
            ["setup", "link", "opencode", "--host", SOLO]
        )
        self.assertExit(first, 0)
        composed = opencode_config(sandbox)
        self.assertIn(OVERLAY_PROVIDER, composed["provider"], first.describe())

        second = sandbox.run(
            ["setup", "link", "claude"], env={"HOST_PROFILE": SOLO}
        )
        self.assertExit(second, 0)
        claude = json.loads(sandbox.read_text(CLAUDE_TARGET))
        self.assertEqual(
            claude["env"].get("ANTHROPIC_AUTH_TOKEN"),
            OVERLAY_TOKEN,
            second.describe(),
        )

        repo_other = os.path.realpath(sandbox.path(REPO_OTHER))
        log = str(sandbox.path(fixtures.OLLAMA_LOG))
        third = sandbox.run(
            ["setup", "all", "--host", repo_other],
            env={"FAKE_OLLAMA_LOG": log},
        )
        self.assertExit(third, 0)
        self.assertEqual(
            sandbox.read_text(fixtures.OLLAMA_LOG).splitlines(),
            ["pull other-model:latest"],
            third.describe(),
        )
        composed = opencode_config(sandbox)
        self.assertIn(
            REPO_OTHER_PROVIDER, composed["provider"], third.describe()
        )
        self.assertNotIn(OVERLAY_PROVIDER, composed["provider"], third.describe())

    def test_t0247_list_hosts_honours_custom_dir_and_skips_non_files(self) -> None:
        """T-0247: CUSTOM_LLM_DIR overlay rows, a directory entry skipped, and `none` path."""
        first = self.sandbox()
        first.write_text("alt-overlay/hosts/solo.jsonc", overlay_profile())
        first.write_text("repo/hosts/dir.jsonc/keep.txt", "")
        alt = str(first.path("alt-overlay"))
        before = first.snapshot()
        result = first.run(["setup", "list-hosts"], env={"CUSTOM_LLM_DIR": alt})
        self.assertExit(result, 0)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                f"repo  {HOST}",
                f"repo  {fixtures.OTHER_HOST_NAME}",
                f"custom_llm  {SOLO}",
            ],
            result.describe(),
        )
        first.assert_unchanged(before)

        second = self.sandbox()
        second.write_text("plain-overlay", "not a directory\n")
        second_before = second.snapshot()
        plain = second.run(
            ["setup", "list-hosts"],
            env={"CUSTOM_LLM_DIR": str(second.path("plain-overlay"))},
        )
        self.assertExit(plain, 0)
        self.assertEqual(
            plain.stdout.splitlines(),
            [f"repo  {HOST}", f"repo  {fixtures.OTHER_HOST_NAME}"],
            plain.describe(),
        )
        second.assert_unchanged(second_before)

        third = self.sandbox()
        third.write_text("repo/hosts/none.jsonc", "{}\n")
        third_before = third.snapshot()
        none = third.run(["setup", "list-hosts"])
        self.assertExit(none, 0)
        none_profile = os.path.realpath(
            third.path("repo/hosts/none.jsonc")
        )
        self.assertEqual(
            none.stdout.splitlines(),
            [
                f"repo  {HOST}",
                f"repo  {none_profile}",
                f"repo  {fixtures.OTHER_HOST_NAME}",
            ],
            none.describe(),
        )
        third.assert_unchanged(third_before)

    def test_t0248_an_unloadable_overlay_profile_fails_the_audit(self) -> None:
        """T-0248: a broken overlay profile fails the audit, naming its path."""
        sandbox = self.sandbox()
        sandbox.write_text(f"{OVERLAY_HOSTS}/bad.jsonc", '{\n  "pull": [\n')

        result = sandbox.run(["sync", "audit"])
        self.assertEqual(result.returncode, 2, result.describe())
        self.assertOnStderr(
            os.path.realpath(sandbox.path(f"{OVERLAY_HOSTS}/bad.jsonc")), result
        )

        sandbox.remove(OVERLAY_HOSTS)
        second = sandbox.run(["sync", "audit"])
        self.assertExit(second, 0)

    def test_t0249_a_plus_in_a_host_spec_is_ignored_in_state_but_fails_a_flag(
        self,
    ) -> None:
        """T-0249: a `+` path in state is ignored; the same `--host` flag is unknown."""
        seeded = self.sandbox()
        seeded.write_text(A_PLUS_PROFILE, overlay_profile())
        plus = os.path.realpath(seeded.path(A_PLUS_PROFILE))
        seeded.write_text(STATE_FILE, f"host={plus}\n")
        before = seeded.snapshot()
        seeded_result = seeded.run(["setup", "ui", "--print-plan"])
        self.assertExit(seeded_result, 0)
        self.assertEqual(seeded_result.stderr, "", seeded_result.describe())
        seeded.assert_unchanged(before)

        clean = self.sandbox()
        clean.write_text(A_PLUS_PROFILE, overlay_profile())
        clean_result = clean.run(["setup", "ui", "--print-plan"])
        self.assertExit(clean_result, 0)
        self.assertEqual(
            plan_words(seeded, seeded_result),
            plan_words(clean, clean_result),
            seeded_result.describe(),
        )

        clean_plus = os.path.realpath(clean.path(A_PLUS_PROFILE))
        clean_before = clean.snapshot()
        flagged = clean.run(
            ["setup", "ui", UI_HOST_FLAG, clean_plus, "--print-plan"]
        )
        self.assertExit(flagged, 1)
        self.assertOnStderr(f"Unknown host: {clean_plus}", flagged)
        clean.assert_unchanged(clean_before)
