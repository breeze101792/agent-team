"""Cases I — the shared skill tree and its SKILL-LIST.md index (T-0286, T-0287)."""

from __future__ import annotations

import re
from pathlib import Path

from tests import harness

SHARED_SKILLS = "repo/skills"
SKILL_INDEX = "repo/SKILL-LIST.md"
SKILL_FILE = "SKILL.md"
NAME_PATTERN = re.compile(r"^[a-z0-9-]+$")
NAME_MAX = 64
DESCRIPTION_MAX = 1024
XML_MARK = "<"
FRONTMATTER_FENCE = "---"


def shared_skills(sandbox: harness.Sandbox) -> dict[str, str]:
    """Map each shared skill name to its group folder, in tree order."""
    prefix = SHARED_SKILLS + "/"
    found: dict[str, str] = {}
    for key in sandbox.snapshot():
        if not key.startswith(prefix):
            continue
        parts = key[len(prefix) :].split("/")
        if len(parts) < 2 or parts[0].startswith(".") or parts[1].startswith("."):
            continue
        found[parts[1]] = parts[0]
    return dict(sorted(found.items()))


def frontmatter(text: str) -> dict[str, str]:
    """Parse the `key: value` pairs of a SKILL.md frontmatter block."""
    lines = text.splitlines()
    if not lines or lines[0] != FRONTMATTER_FENCE:
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line == FRONTMATTER_FENCE:
            return fields
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return {}


def index_rows(text: str) -> dict[str, str]:
    """Map each skill name in the Skills table of SKILL-LIST.md to its group."""
    rows: dict[str, str] = {}
    in_skills = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_skills = line.strip() == "## Skills"
            continue
        if not in_skills or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 2 or not cells[0].startswith("`"):
            continue
        rows[cells[0].strip("`")] = cells[1]
    return rows


class SkillTreeCases(harness.SandboxTestCase):
    def test_t0286_every_skill_has_a_valid_skill_md(self) -> None:
        """T-0286: each skill directory holds a SKILL.md with valid frontmatter."""
        sandbox = self.sandbox(fakes=())
        skills = shared_skills(sandbox)
        self.assertTrue(skills, "no shared skills found under repo/skills")
        for name, group in skills.items():
            with self.subTest(skill=name):
                path = f"{SHARED_SKILLS}/{group}/{name}/{SKILL_FILE}"
                self.assertTrue(sandbox.exists(path), f"missing {path}")
                fields = frontmatter(sandbox.read_text(path))
                declared = fields.get("name", "")
                self.assertEqual(declared, name, f"name field is {declared!r}")
                self.assertLessEqual(len(declared), NAME_MAX, declared)
                self.assertRegex(declared, NAME_PATTERN)
                description = fields.get("description", "")
                self.assertTrue(description, f"{name}: empty description")
                self.assertLessEqual(len(description), DESCRIPTION_MAX, name)
                self.assertNotIn(XML_MARK, description, f"{name}: XML in description")

    def test_t0287_skill_list_matches_the_skill_tree(self) -> None:
        """T-0287: SKILL-LIST.md names exactly the shared skills, with their groups."""
        sandbox = self.sandbox(fakes=())
        skills = shared_skills(sandbox)
        rows = index_rows(sandbox.read_text(SKILL_INDEX))
        self.assertEqual(
            sorted(rows),
            sorted(skills),
            "SKILL-LIST.md Skills table drifted from the skills/ tree",
        )
        for name, group in skills.items():
            self.assertEqual(rows.get(name), group, f"{name}: wrong group row")
