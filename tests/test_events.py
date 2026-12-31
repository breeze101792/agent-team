"""Cases S — agent events, monitor, and hook scripts (T-0290…T-0312)."""

from __future__ import annotations

import json
import os
import re
import shlex
import time
import tomllib

from tests import fixtures, harness

# -- paths ----------------------------------------------------------------

SCRIPT = "scripts/agent-events.py"
SCRIPT_SOURCE = "repo/scripts/agent-events.py"
STATE_HOME = "home/xdg-state"
STATE_DIR = f"{STATE_HOME}/agent-events"
CONFIG_HOME = "home/xdg-config"
CONFIG_DIR = f"{CONFIG_HOME}/agent-events"
CONFIG_FILE = f"{CONFIG_DIR}/config.json"
DEFAULTS_FILE = f"{CONFIG_DIR}/defaults.json"
HOME_STATE_DIR = "home/.local/state/agent-events"
HOME_CONFIG_DIR = "home/.config/agent-events"
HOME_CONFIG_FILE = f"{HOME_CONFIG_DIR}/config.json"
HOME_DEFAULTS_FILE = f"{HOME_CONFIG_DIR}/defaults.json"
REPO_EVENTS_CONFIG = "repo/hooks/agent-events.json"
EVENTS_LINK = f"{HOME_CONFIG_DIR}/agent-events.py"
HOOKS_DIR = f"{HOME_CONFIG_DIR}/hooks"
PLUGIN_LINK = "home/.config/opencode/plugins/agent-events.ts"
PLUGIN_SOURCE = "repo/opencode/plugins/agent-events.ts"
CLAUDE_TARGET = fixtures.CLAUDE_TARGET
CODEX_TARGET = fixtures.CODEX_TARGET
HOST = fixtures.HOST_NAME
CUSTOM_DIR = "custom_llm"
OVERLAY_HOOK = f"{CUSTOM_DIR}/hooks/log.sh"
OVERLAY_CONFIG = f"{CUSTOM_DIR}/agent-events.json"
CUSTOM_PROMPT = f"{CUSTOM_DIR}/AGENTS.md"

# `tmp/` is outside the snapshot, so the payload file never shows up as a
# sandbox change; the scratch scripts and logs sit at the sandbox root.
STDIN_FILE = "tmp/stdin.json"
SCRATCH = "hooks"
EMPTY_BIN = "emptybin"

NO_XDG = {"XDG_STATE_HOME": None, "XDG_CONFIG_HOME": None}
EMPTY_XDG = {"XDG_STATE_HOME": "", "XDG_CONFIG_HOME": ""}
EXECUTABLE = 0o755
BACKUP_SUFFIX = fixtures.BACKUP_SUFFIX

# -- timing ---------------------------------------------------------------

DAY_SECONDS = 24 * 60 * 60
OLD_AGE = 8 * DAY_SECONDS
NEW_AGE = 6 * DAY_SECONDS
WORKING_FRESH_AGE = 870
WORKING_STALE_AGE = 930
NEEDS_AGE = 2000
SLEEP_SECONDS = 5
SCRIPT_TIMEOUT_S = 1
TOTAL_TIMEOUT_S = 1
DEFAULTS_TOTAL_TIMEOUT_S = 10
KILL_SLACK_S = 3.0
KILL_FLOOR_S = 0.5

# -- record and monitor shapes --------------------------------------------

ROW_KEYS = {
    "state",
    "tool",
    "session_id",
    "ts",
    "age_s",
    "cwd",
    "title",
    "event",
    "data",
}
RECORD_KEYS = {
    "v",
    "ts",
    "tool",
    "event",
    "session_id",
    "parent_id",
    "cwd",
    "title",
    "data",
}
WIDTHS = (14, 8, 8, 5, 40, 40)
COLUMN_NAMES = ("STATE", "TOOL", "SESSION", "AGE", "DIR", "TITLE")
GAP = "  "
LAST_COLUMN = 5
SESSION_DISPLAY_CHARS = 8
DIR_TITLE_WIDTH = 40
TRUNCATION_MARK = "…"
AGE_PATTERN = re.compile(r"^[0-9]+[smhd]$")
MAX_LINE_BYTES = 8192
MAX_QUESTIONS = 10
MAX_OPTIONS = 10
MAX_STRING_CHARS = 200
LONG_CWD_CHARS = 60
LONG_QUESTION_CHARS = 60
NO_SESSIONS_TEXT = "no sessions"

# -- hook wiring (IF-0008) ------------------------------------------------

CLAUDE_HOOK_EVENTS = (
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "Stop",
    "StopFailure",
    "Interrupt",
    "SessionStart",
    "SessionEnd",
    "UserPromptSubmit",
)
CODEX_HOOK_EVENTS = (
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "Stop",
    "Interrupt",
    "SessionStart",
    "SessionEnd",
    "UserPromptSubmit",
)
CLAUDE_MATCHER = "AskUserQuestion"
CODEX_MATCHER = "^request_user_input$"
HOOK_SCRIPT = '"${XDG_CONFIG_HOME:-$HOME/.config}/agent-events/agent-events.py"'
OPENCODE_SIGNALS = (
    "session.created",
    "session.deleted",
    "session.execution.started",
    "session.execution.succeeded",
    "session.execution.failed",
    "session.execution.interrupted",
    "permission.asked",
    "permission.replied",
    "form.replied",
    "form.cancelled",
)
QUESTION_TOOL = "question"
PLUGIN_SPAWN_OPTIONS = ("detached: true", "unref()", "stdio")
PLUGIN_SOURCE_TOKENS = ("ctx.location.directory", "ctx.session.get")

# -- script fixtures ------------------------------------------------------

# `sleep` is not one of the sandbox tools, so the slow script waits on the
# sandbox python3 instead.
SLEEP_COMMAND = "python3 -c 'import time; time.sleep({seconds})'"

LOGGER_BODY = """#!/bin/sh
{{
  echo "run {name}"
  echo "cwd=$(pwd)"
  echo "tool=$AGENT_EVENTS_TOOL"
  echo "event=$AGENT_EVENTS_EVENT"
  echo "session=$AGENT_EVENTS_SESSION"
  echo "argv=$*"
  echo "stdin=$(cat)"
}} >> {log}
exit {status}
"""

NOISY_BODY = """#!/bin/sh
echo "run {name}" >> {log}
echo stdout-noise
echo stderr-noise >&2
exit 0
"""

SLEEPER_BODY = """#!/bin/sh
echo "run {name}" >> {log}
{sleep_command}
echo "done {name}" >> {log}
"""

# Resolves `$0` for the hook-name cases: the installed path is what runs.
ARGV_BODY = """#!/bin/sh
{{
  echo "run {name}"
  echo "argv=$0 $*"
  echo "stdin=$(cat)"
}} >> {log}
"""

# Runs only when a shell interpreter is handed the file: the entry is
# `["/bin/sh", "<script>"]` and the script is not executable.
SHELL_BODY = """#!/bin/sh
echo "run {name}" >> {log}
"""

STUB_BODY = """#!/bin/sh
exit 0
"""


# -- helpers --------------------------------------------------------------


def command(*args: str) -> str:
    """The shell command line that runs the event script inside the sandbox."""
    return shlex.join(["python3", SCRIPT, *args])


def xdg_env(sandbox: harness.Sandbox) -> dict[str, str]:
    """The per-case XDG bases, both inside the sandbox."""
    return {
        "XDG_STATE_HOME": str(sandbox.path(STATE_HOME)),
        "XDG_CONFIG_HOME": str(sandbox.path(CONFIG_HOME)),
    }


def emit(
    sandbox: harness.Sandbox,
    tool: str,
    signal: str,
    payload: object = None,
    env: dict[str, str | None] | None = None,
) -> harness.RunResult:
    """Run `emit` with `payload` on stdin; `payload` None means empty stdin."""
    if isinstance(payload, str):
        text = payload
    elif payload is None:
        text = ""
    else:
        text = json.dumps(payload)
    sandbox.write_text(STDIN_FILE, text)
    redirect = shlex.quote(str(sandbox.path(STDIN_FILE)))
    line = f"{command('emit', '--tool', tool, '--event', signal)} < {redirect}"
    return sandbox.run(["bash", "-c", line], env=xdg_env(sandbox) if env is None else env)


def monitor(
    sandbox: harness.Sandbox,
    *args: str,
    env: dict[str, str | None] | None = None,
) -> harness.RunResult:
    """Run `monitor` with the sandbox XDG bases unless the case overrides them."""
    return sandbox.run(
        ["bash", "-c", command("monitor", *args)],
        env=xdg_env(sandbox) if env is None else env,
    )


def records(sandbox: harness.Sandbox, relpath: str) -> list[dict]:
    """The parsed records of one state file, one per line."""
    text = sandbox.read_text(relpath)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def one_record(sandbox: harness.Sandbox, relpath: str) -> dict:
    """The single record of one state file."""
    parsed = records(sandbox, relpath)
    if len(parsed) != 1:
        raise AssertionError(f"{relpath} holds {len(parsed)} record(s), expected 1")
    return parsed[0]


def rows_json(
    sandbox: harness.Sandbox, env: dict[str, str | None] | None = None
) -> list[dict]:
    """The rows of one `monitor --json` run."""
    result = monitor(sandbox, "--json", env=env)
    if result.returncode != 0:
        raise AssertionError(result.describe())
    try:
        parsed = json.loads(result.stdout)
    except ValueError:
        raise AssertionError(result.describe()) from None
    if not isinstance(parsed, list):
        raise AssertionError(result.describe())
    return parsed


def states(
    sandbox: harness.Sandbox, env: dict[str, str | None] | None = None
) -> dict[str, str]:
    """The monitor state of every session, keyed by session id."""
    return {row["session_id"]: row["state"] for row in rows_json(sandbox, env)}


def record_line(
    session_id: str,
    event: str,
    ts: int,
    *,
    tool: str = "claude",
    cwd: str | None = None,
    title: str | None = None,
    data: dict | None = None,
) -> str:
    """One IF-0009 record line, for a state-file fixture."""
    record = {
        "v": 1,
        "ts": ts,
        "tool": tool,
        "event": event,
        "session_id": session_id,
        "parent_id": None,
        "cwd": cwd,
        "title": title,
        "data": {} if data is None else data,
    }
    return json.dumps(record, separators=(",", ":"), ensure_ascii=False) + "\n"


def state_file(sandbox: harness.Sandbox, name: str) -> str:
    """A state-file path inside the case's state directory."""
    return f"{STATE_DIR}/{name}"


def write_config(sandbox: harness.Sandbox, document: dict) -> None:
    """Write the user script config at the case's config path."""
    sandbox.write_text(CONFIG_FILE, json.dumps(document, indent=2) + "\n")


def write_state(sandbox: harness.Sandbox, name: str, text: str) -> str:
    """Write one state file and return its sandbox path."""
    relpath = state_file(sandbox, name)
    sandbox.write_text(relpath, text)
    return relpath


def hook_script(sandbox: harness.Sandbox, name: str, body: str) -> str:
    """Write one executable script in the scratch directory and return its path."""
    relpath = f"{SCRATCH}/{name}"
    sandbox.write_text(relpath, body)
    sandbox.chmod(relpath, EXECUTABLE)
    return str(sandbox.path(relpath))


def log_path(sandbox: harness.Sandbox, name: str) -> str:
    """The absolute path of one scratch log file."""
    return str(sandbox.path(f"{SCRATCH}/{name}"))


def log_lines(sandbox: harness.Sandbox, name: str) -> list[str]:
    """The lines of one scratch log file; empty when the file is absent."""
    relpath = f"{SCRATCH}/{name}"
    if not sandbox.exists(relpath):
        return []
    return sandbox.read_text(relpath).splitlines()


def runs(lines: list[str]) -> list[str]:
    """The script names in the order the logger scripts recorded them."""
    return [line[len("run ") :] for line in lines if line.startswith("run ")]


def log_pairs(lines: list[str]) -> dict[str, str]:
    """The `key=value` lines of the logger script; the first value wins."""
    pairs: dict[str, str] = {}
    for line in lines:
        if "=" in line and not line.startswith("run "):
            key, _, value = line.partition("=")
            pairs.setdefault(key, value)
    return pairs


def header_line() -> str:
    """The IF-0007 header row."""
    cells = []
    for index, (name, width) in enumerate(zip(COLUMN_NAMES, WIDTHS)):
        cells.append(name if index == LAST_COLUMN else f"{name:<{width}}")
    return GAP.join(cells)


def parse_row(line: str) -> list[str]:
    """Split one monitor row into its six cells at the IF-0007 widths."""
    cells: list[str] = []
    start = 0
    for index, width in enumerate(WIDTHS):
        end = start + width
        cells.append(line[start:end].rstrip())
        if index == LAST_COLUMN:
            break
        if line[end : end + len(GAP)] != GAP:
            raise AssertionError(f"no two-space gap after column {index} in {line!r}")
        start = end + len(GAP)
    return cells


def hook_command(tool: str, event: str) -> str:
    """The IF-0008 handler command string for one tool and hook event."""
    return (
        f"python3 {HOOK_SCRIPT} emit --tool {tool} --event {event}"
        " >/dev/null 2>&1 || true"
    )


def claude_hooks(sandbox: harness.Sandbox) -> dict:
    """The `hooks` object of the installed Claude Code settings."""
    return json.loads(sandbox.read_text(CLAUDE_TARGET))["hooks"]


def codex_hooks(sandbox: harness.Sandbox) -> dict:
    """The `hooks` tables of the installed Codex config."""
    return tomllib.loads(sandbox.read_text(CODEX_TARGET))["hooks"]


def hook_commands(sandbox: harness.Sandbox) -> list[str]:
    """Every installed hook command string, from both rendered configs."""
    commands: list[str] = []
    for groups in claude_hooks(sandbox).values():
        for group in groups:
            commands.extend(handler["command"] for handler in group["hooks"])
    for groups in codex_hooks(sandbox).values():
        for group in groups:
            commands.extend(handler["command"] for handler in group["hooks"])
    return commands


def changed_outside_state(
    before: dict, after: dict, allowed: frozenset[str]
) -> set[str]:
    """Snapshot keys that changed outside the state directory and its ancestors."""
    prefix = STATE_DIR + "/"
    return {
        key
        for key in set(before) | set(after)
        if before.get(key) != after.get(key)
        and not key.startswith(prefix)
        and key not in allowed
    }


class EventsCases(harness.SandboxTestCase):
    # -- shared assertions ------------------------------------------------

    def assertSilent(self, result: harness.RunResult) -> None:  # noqa: N802
        """Assert the tool-facing run printed nothing on either stream."""
        self.assertEqual(result.stdout, "", result.describe())
        self.assertEqual(result.stderr, "", result.describe())

    # -- emit records -----------------------------------------------------

    def test_t0290_claude_stop_becomes_one_record(self) -> None:
        """T-0290: a Claude Stop payload becomes one IF-0009 record, silently."""
        sandbox = self.sandbox()
        payload = {
            "session_id": "s1",
            "cwd": "/work/p",
            "hook_event_name": "Stop",
        }
        result = emit(sandbox, "claude", "Stop", payload)
        self.assertExit(result, 0)
        self.assertSilent(result)
        relpath = state_file(sandbox, "claude-s1.jsonl")
        self.assertExists(sandbox, relpath, result)
        text = sandbox.read_text(relpath)
        self.assertEqual(text.count("\n"), 1, result.describe())
        self.assertTrue(text.endswith("\n"), result.describe())
        written = json.loads(text)
        self.assertEqual(set(written), RECORD_KEYS, result.describe())
        self.assertEqual(written["v"], 1, result.describe())
        self.assertIsInstance(written["ts"], int, result.describe())
        self.assertEqual(written["tool"], "claude", result.describe())
        self.assertEqual(written["event"], "agent.stop", result.describe())
        self.assertEqual(written["session_id"], "s1", result.describe())
        self.assertIsNone(written["parent_id"], result.describe())
        self.assertEqual(written["cwd"], "/work/p", result.describe())
        self.assertIsNone(written["title"], result.describe())
        self.assertEqual(written["data"], {"outcome": "ok"}, result.describe())

    def test_t0291_claude_pretooluse_ask_and_other_tools(self) -> None:
        """T-0291: only an AskUserQuestion PreToolUse payload writes a record."""
        sandbox = self.sandbox()
        questions = [
            {
                "header": "Scope",
                "question": "Which?",
                "options": [{"label": "a", "description": "x"}, "b"],
            }
        ]
        asked = emit(
            sandbox,
            "claude",
            "PreToolUse",
            {
                "session_id": "s1",
                "cwd": "/work/p",
                "tool_name": "AskUserQuestion",
                "tool_input": {"questions": questions},
            },
        )
        self.assertExit(asked, 0)
        self.assertSilent(asked)
        written = one_record(sandbox, state_file(sandbox, "claude-s1.jsonl"))
        self.assertEqual(written["event"], "agent.ask", asked.describe())
        self.assertEqual(
            written["data"],
            {
                "questions": [
                    {"header": "Scope", "question": "Which?", "options": ["a", "b"]}
                ]
            },
            asked.describe(),
        )
        before = sandbox.snapshot()
        other = emit(
            sandbox,
            "claude",
            "PreToolUse",
            {"session_id": "s2", "tool_name": "Bash", "tool_input": {"command": "ls"}},
        )
        self.assertExit(other, 0)
        self.assertSilent(other)
        sandbox.assert_unchanged(before)

    def test_t0292_codex_hook_mapping(self) -> None:
        """T-0292: the Codex hook payloads map to the canonical records."""
        sandbox = self.sandbox()
        cases = (
            (
                "codex-stop",
                "Stop",
                {"session_id": "codex-stop", "cwd": "/work/p"},
                "agent.stop",
                {"outcome": "ok"},
            ),
            (
                "codex-ask",
                "PreToolUse",
                {
                    "session_id": "codex-ask",
                    "tool_name": "request_user_input",
                    "tool_input": {
                        "questions": [
                            {"header": "Scope", "question": "Which?", "options": ["a"]}
                        ]
                    },
                },
                "agent.ask",
                {
                    "questions": [
                        {"header": "Scope", "question": "Which?", "options": ["a"]}
                    ]
                },
            ),
            (
                "codex-perm",
                "PermissionRequest",
                {"session_id": "codex-perm", "tool_name": "Bash"},
                "permission.ask",
                {"tool": "Bash"},
            ),
            (
                "codex-resume",
                "PostToolUse",
                {"session_id": "codex-resume", "tool_name": "Bash"},
                "turn.resume",
                {},
            ),
        )
        for session, signal, payload, event, data in cases:
            with self.subTest(signal=signal):
                result = emit(sandbox, "codex", signal, payload)
                self.assertExit(result, 0)
                self.assertSilent(result)
                written = one_record(
                    sandbox, state_file(sandbox, f"codex-{session}.jsonl")
                )
                self.assertEqual(written["event"], event, result.describe())
                self.assertEqual(written["data"], data, result.describe())
                self.assertEqual(written["tool"], "codex", result.describe())

        before = sandbox.snapshot()
        ignored = emit(
            sandbox,
            "codex",
            "PreToolUse",
            {"session_id": "codex-bash", "tool_name": "Bash"},
        )
        self.assertExit(ignored, 0)
        self.assertSilent(ignored)
        sandbox.assert_unchanged(before)

    def test_t0293_opencode_and_claude_signal_mapping(self) -> None:
        """T-0293: every canonical and Claude signal maps as the tables state."""
        sandbox = self.sandbox()
        canonical = (
            (
                "agent.ask",
                {
                    "session_id": "op-ask",
                    "cwd": "/work/p",
                    "data": {
                        "questions": [
                            {
                                "header": "Scope",
                                "prompt": "Which tools?",
                                "options": [{"label": "a"}, "b"],
                            }
                        ]
                    },
                },
                "agent.ask",
                {
                    "questions": [
                        {
                            "header": "Scope",
                            "question": "Which tools?",
                            "options": ["a", "b"],
                        }
                    ]
                },
            ),
            (
                "agent.stop",
                {"session_id": "op-failed", "data": {"outcome": "failed"}},
                "agent.stop",
                {"outcome": "failed"},
            ),
            (
                "agent.stop",
                {"session_id": "op-interrupted", "data": {"outcome": "interrupted"}},
                "agent.stop",
                {"outcome": "interrupted"},
            ),
            (
                "permission.ask",
                {"session_id": "op-perm", "data": {"tool": "Bash"}},
                "permission.ask",
                {"tool": "Bash"},
            ),
            ("turn.resume", {"session_id": "op-resume"}, "turn.resume", {}),
            ("session.start", {"session_id": "op-start"}, "session.start", {}),
            ("session.end", {"session_id": "op-end"}, "session.end", {}),
            ("turn.start", {"session_id": "op-turn"}, "turn.start", {}),
        )
        for signal, payload, event, data in canonical:
            session = payload["session_id"]
            with self.subTest(signal=signal, session=session):
                result = emit(sandbox, "opencode", signal, payload)
                self.assertExit(result, 0)
                self.assertSilent(result)
                written = one_record(
                    sandbox, state_file(sandbox, f"opencode-{session}.jsonl")
                )
                self.assertEqual(written["event"], event, result.describe())
                self.assertEqual(written["data"], data, result.describe())

        claude = (
            ("StopFailure", {"session_id": "c-failed"}, "failed"),
            ("Interrupt", {"session_id": "c-interrupted"}, "interrupted"),
        )
        for signal, payload, outcome in claude:
            session = payload["session_id"]
            with self.subTest(signal=signal):
                result = emit(sandbox, "claude", signal, payload)
                self.assertExit(result, 0)
                self.assertSilent(result)
                written = one_record(
                    sandbox, state_file(sandbox, f"claude-{session}.jsonl")
                )
                self.assertEqual(written["event"], "agent.stop", result.describe())
                self.assertEqual(
                    written["data"], {"outcome": outcome}, result.describe()
                )

        started = emit(
            sandbox,
            "claude",
            "SessionStart",
            {"session_id": "c-startup", "source": "startup"},
        )
        self.assertExit(started, 0)
        self.assertSilent(started)
        self.assertEqual(
            one_record(sandbox, state_file(sandbox, "claude-c-startup.jsonl"))["event"],
            "session.start",
            started.describe(),
        )
        for source in ("compact", "clear"):
            with self.subTest(source=source):
                before = sandbox.snapshot()
                ignored = emit(
                    sandbox,
                    "claude",
                    "SessionStart",
                    {"session_id": f"c-{source}", "source": source},
                )
                self.assertExit(ignored, 0)
                self.assertSilent(ignored)
                sandbox.assert_unchanged(before)

    def test_t0294_normalisation_caps_and_line_size(self) -> None:
        """T-0294: caps, defaults and the 8192-byte line limit hold."""
        sandbox = self.sandbox()
        questions = [
            {
                "header": f"h{index}",
                "question": f"q{index:02d}" + "x" * (MAX_STRING_CHARS - 3),
                "options": [
                    f"o{index}-{slot}" for slot in range(MAX_OPTIONS + 2)
                ],
            }
            for index in range(MAX_QUESTIONS + 2)
        ]
        questions[1]["question"] = "L" * 250
        questions[0]["options"].append({"header": "no label"})
        result = emit(
            sandbox,
            "opencode",
            "agent.ask",
            {"session_id": "caps", "data": {"questions": questions}},
        )
        self.assertExit(result, 0)
        self.assertSilent(result)
        written = one_record(sandbox, state_file(sandbox, "opencode-caps.jsonl"))
        kept = written["data"]["questions"]
        self.assertEqual(len(kept), MAX_QUESTIONS, result.describe())
        self.assertEqual(
            len(kept[0]["options"]), MAX_OPTIONS, result.describe()
        )
        self.assertEqual(kept[0]["options"][-1], "o0-9", result.describe())
        self.assertEqual(
            len(kept[1]["question"]), MAX_STRING_CHARS, result.describe()
        )
        self.assertEqual(kept[1]["question"], "L" * MAX_STRING_CHARS, result.describe())

        for session, payload in (
            ("stop-data-absent", {"session_id": "stop-data-absent"}),
            ("stop-bogus", {"session_id": "stop-bogus", "data": {"outcome": "bogus"}}),
        ):
            with self.subTest(session=session):
                run = emit(sandbox, "opencode", "agent.stop", payload)
                self.assertExit(run, 0)
                self.assertSilent(run)
                written = one_record(
                    sandbox, state_file(sandbox, f"opencode-{session}.jsonl")
                )
                self.assertEqual(
                    written["data"], {"outcome": "ok"}, run.describe()
                )

        bare = emit(sandbox, "opencode", "turn.start", {"session_id": "turn-bare"})
        self.assertExit(bare, 0)
        self.assertSilent(bare)
        self.assertEqual(
            one_record(sandbox, state_file(sandbox, "opencode-turn-bare.jsonl"))["data"],
            {},
            bare.describe(),
        )

        # A payload whose encoded line would exceed the limit: trailing
        # questions go until the line fits, and no further.
        huge = [
            {
                "header": f"H{index}",
                "question": f"Q{index:02d}" + "y" * (MAX_STRING_CHARS - 3),
                "options": [
                    f"p{index:02d}{slot:02d}" + "z" * (MAX_STRING_CHARS - 6)
                    for slot in range(MAX_OPTIONS)
                ],
            }
            for index in range(MAX_QUESTIONS)
        ]
        big = emit(
            sandbox,
            "opencode",
            "agent.ask",
            {"session_id": "big", "data": {"questions": huge}},
        )
        self.assertExit(big, 0)
        self.assertSilent(big)
        relpath = state_file(sandbox, "opencode-big.jsonl")
        text = sandbox.read_text(relpath)
        self.assertLessEqual(len(text.encode("utf-8")), MAX_LINE_BYTES, big.describe())
        parsed = json.loads(text)
        self.assertEqual(
            json.dumps(parsed, separators=(",", ":"), ensure_ascii=False) + "\n",
            text,
            big.describe(),
        )
        dropped = parsed["data"]["questions"]
        self.assertTrue(0 < len(dropped) < MAX_QUESTIONS, big.describe())
        self.assertEqual(dropped, huge[: len(dropped)], big.describe())
        one_more = dict(parsed, data={"questions": dropped + [huge[len(dropped)]]})
        encoded = (
            json.dumps(one_more, separators=(",", ":"), ensure_ascii=False) + "\n"
        ).encode("utf-8")
        self.assertGreater(len(encoded), MAX_LINE_BYTES, big.describe())

    def test_t0295_session_file_names_and_state_dir_mode(self) -> None:
        """T-0295: session ids are sanitised, truncated, and kept in one dir."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        result = emit(sandbox, "claude", "Stop", {"session_id": "../../x y/z"})
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertEqual(
            os.stat(sandbox.path(STATE_DIR)).st_mode & 0o7777,
            0o700,
            result.describe(),
        )
        long_id = "A" * 150
        session_cases = (
            (long_id, f"claude-{'A' * 100}.jsonl"),
            ("", "claude-unknown.jsonl"),
            (None, "claude-unknown.jsonl"),
        )
        for session_id, expected in session_cases:
            with self.subTest(session_id=session_id):
                payload = {} if session_id is None else {"session_id": session_id}
                run = emit(sandbox, "claude", "Stop", payload)
                self.assertExit(run, 0)
                self.assertSilent(run)
                self.assertExists(sandbox, state_file(sandbox, expected), run)
        self.assertExists(sandbox, state_file(sandbox, "claude-.._.._x_y_z.jsonl"), result)
        after = sandbox.snapshot()
        allowed = frozenset({STATE_HOME, STATE_DIR, "home"})
        self.assertEqual(
            changed_outside_state(before, after, allowed),
            set(),
            result.describe(),
        )
        unknowns = records(sandbox, state_file(sandbox, "claude-unknown.jsonl"))
        self.assertEqual(len(unknowns), 2, result.describe())

    def test_t0296_partial_last_line_is_skipped_by_monitor(self) -> None:
        """T-0296: two records and a truncated line; the later record wins."""
        sandbox = self.sandbox()
        first = emit(sandbox, "opencode", "turn.start", {"session_id": "s1"})
        self.assertExit(first, 0)
        self.assertSilent(first)
        second = emit(
            sandbox,
            "opencode",
            "agent.ask",
            {"session_id": "s1", "data": {"questions": [{"question": "Which?"}]}},
        )
        self.assertExit(second, 0)
        self.assertSilent(second)
        relpath = state_file(sandbox, "opencode-s1.jsonl")
        sandbox.append_text(relpath, '{"broken"')
        lines = sandbox.read_text(relpath).splitlines()
        self.assertEqual(len(lines), 3, second.describe())
        json.loads(lines[0])
        json.loads(lines[1])
        self.assertEqual(lines[2], '{"broken"', second.describe())

        table = monitor(sandbox)
        self.assertExit(table, 0)
        self.assertEqual(table.stderr, "", table.describe())
        rows = table.stdout.splitlines()
        self.assertEqual(len(rows), 2, table.describe())
        cells = parse_row(rows[1])
        self.assertEqual(cells[0], "NEEDS-ANSWER", table.describe())
        self.assertEqual(cells[2], "s1", table.describe())

        payload = rows_json(sandbox)
        self.assertEqual(len(payload), 1, table.describe())
        self.assertEqual(payload[0]["session_id"], "s1", table.describe())
        self.assertEqual(payload[0]["event"], "agent.ask", table.describe())
        self.assertEqual(payload[0]["state"], "NEEDS-ANSWER", table.describe())

    # -- fail-open --------------------------------------------------------

    def test_t0297_failures_are_silent_and_write_no_record(self) -> None:
        """T-0297: malformed stdin, an unwritable dir and a bad config are silent."""
        with self.subTest(states="A, B"):
            sandbox = self.sandbox()
            before = sandbox.snapshot()
            for payload in ("not json", [1, 2]):
                result = emit(sandbox, "claude", "Stop", payload)
                self.assertExit(result, 0)
                self.assertSilent(result)
            sandbox.assert_unchanged(before)

        with self.subTest(state="C"):
            other = self.sandbox()
            env = {**xdg_env(other), "XDG_CONFIG_HOME": None}
            now = time.time()
            old = state_file(other, "old.jsonl")
            other.write_text(old, record_line("old1", "turn.start", int(now)))
            other.write_text(
                state_file(other, "s9.jsonl"), record_line("s9", "turn.start", int(now))
            )
            other.set_mtime(old, now - OLD_AGE)
            other.chmod(STATE_DIR, 0o500)
            self.addCleanup(other.chmod, STATE_DIR, 0o700)
            before = other.snapshot()
            result = emit(other, "claude", "Stop", {"session_id": "s1"}, env=env)
            self.assertExit(result, 0)
            self.assertSilent(result)
            other.assert_unchanged(before)
            self.assertTrue(other.exists(old), result.describe())

        with self.subTest(state="D"):
            other = self.sandbox()
            other.write_text(CONFIG_FILE, "{bad json")
            result = emit(other, "claude", "Stop", {"session_id": "s1"})
            self.assertExit(result, 0)
            self.assertSilent(result)
            written = one_record(other, state_file(other, "claude-s1.jsonl"))
            self.assertEqual(written["event"], "agent.stop", result.describe())

        with self.subTest(state="E"):
            # Empty stdin is `{}` per IF-0007, so the record lands under the
            # `unknown` session name.
            sandbox = self.sandbox()
            result = emit(sandbox, "claude", "Stop", None)
            self.assertExit(result, 0)
            self.assertSilent(result)
            written = one_record(sandbox, state_file(sandbox, "claude-unknown.jsonl"))
            self.assertEqual(written["session_id"], "unknown", result.describe())
            self.assertEqual(written["event"], "agent.stop", result.describe())
            self.assertEqual(written["data"], {"outcome": "ok"}, result.describe())

    def test_t0298_misuse_exits_two_and_help_exits_zero(self) -> None:
        """T-0298: five misuse forms exit 2; `--help` prints usage and exits 0."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        misuse = (
            ("emit", "--tool", "nope", "--event", "Stop"),
            ("emit", "--tool", "claude"),
            ("emit",),
            ("bogus",),
            ("monitor", "--bogus"),
        )
        for args in misuse:
            with self.subTest(args=args):
                result = sandbox.run(
                    ["bash", "-c", command(*args)], env=xdg_env(sandbox)
                )
                self.assertExit(result, 2)
                self.assertTrue(result.stderr.strip(), result.describe())
        sandbox.assert_unchanged(before)

        helped = sandbox.run(["bash", "-c", command("--help")], env=xdg_env(sandbox))
        self.assertExit(helped, 0)
        self.assertEqual(helped.stderr, "", helped.describe())
        self.assertOnStdout("usage:", helped)
        self.assertOnStdout("emit", helped)
        self.assertOnStdout("monitor", helped)
        sandbox.assert_unchanged(before)

    # -- prune and scripts ------------------------------------------------

    def test_t0299_old_state_files_are_pruned(self) -> None:
        """T-0299: only `*.jsonl` files older than seven days are removed."""
        sandbox = self.sandbox()
        now = time.time()
        old = state_file(sandbox, "old.jsonl")
        fresh = state_file(sandbox, "new.jsonl")
        note = state_file(sandbox, "notes.txt")
        for relpath, age in (
            (old, OLD_AGE),
            (fresh, NEW_AGE),
            (note, OLD_AGE),
        ):
            sandbox.write_text(relpath, record_line("x", "turn.start", int(now)))
            sandbox.set_mtime(relpath, now - age)
        result = emit(sandbox, "claude", "Stop", {"session_id": "s1"})
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertMissing(sandbox, old, result)
        self.assertExists(sandbox, fresh, result)
        self.assertExists(sandbox, note, result)
        self.assertExists(sandbox, state_file(sandbox, "claude-s1.jsonl"), result)

    def test_t0300_scripts_run_in_order_with_limits(self) -> None:
        """T-0300: script order, env, cwd, stdin, timeouts and total budget."""
        sandbox = self.sandbox()
        payload = {"session_id": "s1", "cwd": "/work/p"}

        log = log_path(sandbox, "log.txt")
        one = hook_script(
            sandbox,
            "one.sh",
            LOGGER_BODY.format(name="one", log=log, status=7),
        )
        two = hook_script(
            sandbox,
            "two.sh",
            SLEEPER_BODY.format(
                name="two",
                log=log,
                sleep_command=SLEEP_COMMAND.format(seconds=SLEEP_SECONDS),
            ),
        )
        three = hook_script(
            sandbox, "three.sh", NOISY_BODY.format(name="three", log=log)
        )
        write_config(
            sandbox,
            {
                "scripts": {
                    "agent.stop": [
                        {"cmd": [one]},
                        {"cmd": [two], "timeout_s": SCRIPT_TIMEOUT_S},
                        {"cmd": [three]},
                    ]
                }
            },
        )
        started = time.monotonic()
        result = emit(sandbox, "claude", "Stop", payload)
        elapsed = time.monotonic() - started
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertLess(elapsed, KILL_SLACK_S, result.describe())
        self.assertGreaterEqual(elapsed, KILL_FLOOR_S, result.describe())
        lines = log_lines(sandbox, "log.txt")
        self.assertEqual(runs(lines), ["one", "two", "three"], result.describe())
        self.assertNotIn("done two", lines, result.describe())
        pairs = log_pairs(lines)
        self.assertEqual(pairs.get("tool"), "claude", result.describe())
        self.assertEqual(pairs.get("event"), "agent.stop", result.describe())
        self.assertEqual(pairs.get("session"), "s1", result.describe())
        self.assertEqual(pairs.get("argv"), "", result.describe())
        self.assertEqual(
            os.path.realpath(pairs.get("cwd", "")),
            os.path.realpath(str(sandbox.path(STATE_DIR))),
            result.describe(),
        )
        record_text = sandbox.read_text(state_file(sandbox, "claude-s1.jsonl"))
        self.assertEqual(
            pairs.get("stdin"), record_text.rstrip("\n"), result.describe()
        )

        # Two 5 s scripts under a 1 s total budget: the phase ends near 1 s and
        # the second script is killed or never started.
        with self.subTest(phase="total-budget"):
            budget_log = log_path(sandbox, "budget.txt")
            fast_cfg = {
                "total_timeout_s": TOTAL_TIMEOUT_S,
                "scripts": {
                    "agent.stop": [
                        {
                            "cmd": [
                                hook_script(
                                    sandbox,
                                    "slow-a.sh",
                                    SLEEPER_BODY.format(
                                        name="a",
                                        log=budget_log,
                                        sleep_command=SLEEP_COMMAND.format(
                                            seconds=SLEEP_SECONDS
                                        ),
                                    ),
                                )
                            ],
                            "timeout_s": SLEEP_SECONDS,
                        },
                        {
                            "cmd": [
                                hook_script(
                                    sandbox,
                                    "slow-b.sh",
                                    SLEEPER_BODY.format(
                                        name="b",
                                        log=budget_log,
                                        sleep_command=SLEEP_COMMAND.format(
                                            seconds=SLEEP_SECONDS
                                        ),
                                    ),
                                )
                            ],
                            "timeout_s": SLEEP_SECONDS,
                        },
                    ]
                },
            }
            write_config(sandbox, fast_cfg)
            started = time.monotonic()
            run = emit(sandbox, "claude", "Stop", payload)
            elapsed = time.monotonic() - started
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertLess(elapsed, KILL_SLACK_S, run.describe())
            budget_lines = log_lines(sandbox, "budget.txt")
            self.assertNotIn("done a", budget_lines, run.describe())
            self.assertNotIn("done b", budget_lines, run.describe())

        # Invalid entries are skipped and the valid sibling still runs.
        with self.subTest(phase="invalid-entries"):
            skip_log = log_path(sandbox, "skip.txt")
            rejected = hook_script(
                sandbox,
                "rejected.sh",
                LOGGER_BODY.format(name="rejected", log=skip_log, status=0),
            )
            sibling = hook_script(
                sandbox,
                "sibling.sh",
                LOGGER_BODY.format(name="sibling", log=skip_log, status=0),
            )
            write_config(
                sandbox,
                {
                    "scripts": {
                        "agent.stop": [
                            {"cmd": [rejected], "timeout_s": 0},
                            {"cmd": [rejected], "timeout_s": 61},
                            {"timeout_s": 5},
                            {"cmd": [sibling]},
                        ]
                    }
                },
            )
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(
                runs(log_lines(sandbox, "skip.txt")), ["sibling"], run.describe()
            )

        # A zero total budget means no script runs at all.
        with self.subTest(phase="zero-total-budget"):
            zero_log = log_path(sandbox, "zero.txt")
            quiet = hook_script(
                sandbox,
                "quiet.sh",
                LOGGER_BODY.format(name="quiet", log=zero_log, status=0),
            )
            write_config(
                sandbox,
                {
                    "total_timeout_s": 0,
                    "scripts": {"agent.stop": [{"cmd": [quiet]}]},
                },
            )
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(log_lines(sandbox, "zero.txt"), [], run.describe())

    # -- monitor ----------------------------------------------------------

    def test_t0301_states_and_staleness(self) -> None:
        """T-0301: every event maps to its state; only WORKING goes STALE."""
        sandbox = self.sandbox()
        now = int(time.time())
        questions = {"questions": []}
        fixtures_written = (
            ("approval.jsonl", record_line("perm1", "permission.ask", now, data={"tool": "Bash"})),
            ("answer.jsonl", record_line("ask1", "agent.ask", now, data=questions)),
            ("turn-start.jsonl", record_line("turn1", "turn.start", now)),
            ("turn-resume.jsonl", record_line("resume1", "turn.resume", now)),
            ("session-start.jsonl", record_line("start1", "session.start", now)),
            ("failed.jsonl", record_line("failed1", "agent.stop", now, data={"outcome": "failed"})),
            ("stopped-ok.jsonl", record_line("stopped1", "agent.stop", now, data={"outcome": "ok"})),
            (
                "stopped-interrupted.jsonl",
                record_line("interrupted1", "agent.stop", now, data={"outcome": "interrupted"}),
            ),
            ("ended.jsonl", record_line("ended1", "session.end", now)),
            (
                "fresh-working.jsonl",
                record_line("fresh1", "turn.start", now - WORKING_FRESH_AGE),
            ),
            (
                "stale-working.jsonl",
                record_line("stale1", "turn.start", now - WORKING_STALE_AGE),
            ),
            (
                "old-answer.jsonl",
                record_line("oldask", "agent.ask", now - NEEDS_AGE, data=questions),
            ),
            (
                "old-approval.jsonl",
                record_line("oldperm", "permission.ask", now - NEEDS_AGE, data={"tool": None}),
            ),
        )
        for name, text in fixtures_written:
            write_state(sandbox, name, text)
        expected = {
            "perm1": "NEEDS-APPROVAL",
            "ask1": "NEEDS-ANSWER",
            "turn1": "WORKING",
            "resume1": "WORKING",
            "start1": "WORKING",
            "failed1": "FAILED",
            "stopped1": "STOPPED",
            "interrupted1": "STOPPED",
            "ended1": "ENDED",
            "fresh1": "WORKING",
            "stale1": "STALE",
            "oldask": "NEEDS-ANSWER",
            "oldperm": "NEEDS-APPROVAL",
        }
        result = monitor(sandbox)
        self.assertExit(result, 0)
        self.assertEqual(result.stderr, "", result.describe())
        self.assertEqual(states(sandbox), expected, result.describe())

    def test_t0302_monitor_columns_truncation_and_json(self) -> None:
        """T-0302: the table columns, truncation, order and JSON fields."""
        sandbox = self.sandbox()
        now = int(time.time())
        long_cwd = "/" + "a" * (LONG_CWD_CHARS - 1)
        long_question = "Q" * LONG_QUESTION_CHARS
        arranged = (
            (
                "ask-long.jsonl",
                record_line(
                    "session-abcdefghij",
                    "agent.ask",
                    now,
                    tool="opencode",
                    cwd=long_cwd,
                    data={
                        "questions": [
                            {"header": "H", "question": long_question, "options": []}
                        ]
                    },
                ),
            ),
            (
                "ask-title.jsonl",
                record_line(
                    "emptyq",
                    "agent.ask",
                    now - 5,
                    cwd="/work/p",
                    title="Title from record",
                    data={"questions": []},
                ),
            ),
            ("working-bare.jsonl", record_line("bare", "turn.start", now - 10)),
            (
                "working-tie-b.jsonl",
                record_line("tie-b", "turn.resume", now - 20, cwd="/work/tie"),
            ),
            (
                "working-tie-a.jsonl",
                record_line("tie-a", "turn.resume", now - 20, cwd="/work/tie"),
            ),
            (
                "failed.jsonl",
                record_line(
                    "failed-one", "agent.stop", now - 30, data={"outcome": "failed"}
                ),
            ),
            (
                "stopped.jsonl",
                record_line(
                    "stopped-one", "agent.stop", now - 40, data={"outcome": "ok"}
                ),
            ),
            ("ended.jsonl", record_line("ended-one", "session.end", now - 50)),
        )
        for name, text in arranged:
            write_state(sandbox, name, text)
        dir_tail = long_cwd[-(DIR_TITLE_WIDTH - 1) :]
        title_head = long_question[: DIR_TITLE_WIDTH - 1]
        expected = [
            (
                "NEEDS-ANSWER",
                "opencode",
                "session-",
                f"{TRUNCATION_MARK}{dir_tail}",
                f"{title_head}{TRUNCATION_MARK}",
            ),
            ("NEEDS-ANSWER", "claude", "emptyq", "/work/p", "Title from record"),
            ("WORKING", "claude", "bare", "-", "-"),
            ("WORKING", "claude", "tie-a", "/work/tie", "-"),
            ("WORKING", "claude", "tie-b", "/work/tie", "-"),
            ("FAILED", "claude", "failed-o", "-", "-"),
            ("STOPPED", "claude", "stopped-", "-", "-"),
            ("ENDED", "claude", "ended-on", "-", "-"),
        ]

        result = monitor(sandbox)
        self.assertExit(result, 0)
        self.assertEqual(result.stderr, "", result.describe())
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], header_line(), result.describe())
        self.assertEqual(
            len(lines) - 1, len(expected), f"{expected}\n{result.describe()}"
        )
        for index, (line, want) in enumerate(zip(lines[1:], expected)):
            with self.subTest(row=index):
                cells = parse_row(line)
                self.assertEqual(len(cells), len(COLUMN_NAMES), result.describe())
                self.assertRegex(cells[3], AGE_PATTERN, result.describe())
                self.assertEqual(cells[2][:SESSION_DISPLAY_CHARS], cells[2], result.describe())
                self.assertLessEqual(len(cells[4]), DIR_TITLE_WIDTH, result.describe())
                self.assertLessEqual(
                    len(cells[5]), DIR_TITLE_WIDTH, result.describe()
                )
                self.assertEqual(
                    [cells[0], cells[1], cells[2], cells[4], cells[5]],
                    list(want),
                    result.describe(),
                )

        payload = monitor(sandbox, "--json")
        self.assertExit(payload, 0)
        self.assertEqual(payload.stderr, "", payload.describe())
        rows = json.loads(payload.stdout)
        self.assertEqual(len(rows), len(expected), payload.describe())
        for row in rows:
            self.assertEqual(set(row), ROW_KEYS, payload.describe())
            self.assertIsInstance(row["ts"], int, payload.describe())
            self.assertIsInstance(row["age_s"], int, payload.describe())
            self.assertIsInstance(row["data"], dict, payload.describe())
        by_session = {row["session_id"]: row for row in rows}
        bare = by_session["bare"]
        self.assertIsNone(bare["cwd"], payload.describe())
        self.assertIsNone(bare["title"], payload.describe())
        first = rows[0]
        self.assertEqual(first["session_id"], "session-abcdefghij", payload.describe())
        self.assertEqual(first["cwd"], long_cwd, payload.describe())
        self.assertEqual(first["title"], long_question, payload.describe())
        self.assertEqual(first["event"], "agent.ask", payload.describe())

    def test_t0303_empty_or_missing_state_dir(self) -> None:
        """T-0303: no state directory prints `no sessions` or `[]`, exit 0."""
        sandbox = self.sandbox()
        before = sandbox.snapshot()
        missing = monitor(sandbox)
        self.assertExit(missing, 0)
        self.assertEqual(missing.stderr, "", missing.describe())
        self.assertEqual(missing.stdout, f"{NO_SESSIONS_TEXT}\n", missing.describe())
        missing_json = monitor(sandbox, "--json")
        self.assertExit(missing_json, 0)
        self.assertEqual(missing_json.stdout, "[]\n", missing_json.describe())
        sandbox.assert_unchanged(before)

        write_state(sandbox, "placeholder.txt", "")
        sandbox.remove(state_file(sandbox, "placeholder.txt"))
        empty = monitor(sandbox)
        self.assertExit(empty, 0)
        self.assertEqual(empty.stderr, "", empty.describe())
        self.assertEqual(empty.stdout, f"{NO_SESSIONS_TEXT}\n", empty.describe())
        empty_json = monitor(sandbox, "--json")
        self.assertExit(empty_json, 0)
        self.assertEqual(empty_json.stdout, "[]\n", empty_json.describe())

    # -- hook wiring ------------------------------------------------------

    def test_t0304_rendered_hook_entries(self) -> None:
        """T-0304: both rendered configs carry exactly the IF-0008 hook entries."""
        sandbox = self.sandbox()
        result = sandbox.run(["setup", "render", "--host", HOST])
        self.assertExit(result, 0)
        claude = claude_hooks(sandbox)
        self.assertEqual(
            sorted(claude), sorted(CLAUDE_HOOK_EVENTS), result.describe()
        )
        for event, groups in claude.items():
            with self.subTest(tool="claude", event=event):
                self.assertEqual(len(groups), 1, result.describe())
                group = groups[0]
                expected_keys = {"hooks"}
                if event == "PreToolUse":
                    expected_keys.add("matcher")
                    self.assertEqual(group["matcher"], CLAUDE_MATCHER, result.describe())
                self.assertEqual(set(group), expected_keys, result.describe())
                self.assertNotIn("timeout", group, result.describe())
                self.assertEqual(len(group["hooks"]), 1, result.describe())
                handler = group["hooks"][0]
                self.assertEqual(
                    handler,
                    {
                        "type": "command",
                        "command": hook_command("claude", event),
                    },
                    result.describe(),
                )

        codex = codex_hooks(sandbox)
        self.assertEqual(
            sorted(codex), sorted(CODEX_HOOK_EVENTS), result.describe()
        )
        for event, groups in codex.items():
            with self.subTest(tool="codex", event=event):
                self.assertEqual(len(groups), 1, result.describe())
                group = groups[0]
                expected_keys = {"hooks"}
                if event == "PreToolUse":
                    expected_keys.add("matcher")
                    self.assertEqual(group["matcher"], CODEX_MATCHER, result.describe())
                self.assertEqual(set(group), expected_keys, result.describe())
                self.assertNotIn("timeout", group, result.describe())
                self.assertEqual(len(group["hooks"]), 1, result.describe())
                handler = group["hooks"][0]
                self.assertEqual(
                    handler,
                    {
                        "type": "command",
                        "command": hook_command("codex", event),
                    },
                    result.describe(),
                )

        checked = sandbox.run(["setup", "render", "--host", HOST, "--check"])
        self.assertExit(checked, 0)

    def test_t0305_script_and_plugin_install(self) -> None:
        """T-0305: link installs the script and plugin, and reports a dry run."""
        sandbox = self.sandbox()
        result = sandbox.run(["setup", "link", "opencode,claude,codex"])
        self.assertExit(result, 0)
        snapshot = sandbox.snapshot()
        self.assertEqual(
            snapshot[EVENTS_LINK].kind, "link", result.describe()
        )
        self.assertEqual(
            os.path.realpath(sandbox.readlink(EVENTS_LINK)),
            os.path.realpath(str(sandbox.path(SCRIPT_SOURCE))),
            result.describe(),
        )
        self.assertEqual(
            snapshot[HOME_CONFIG_DIR].kind, "dir", result.describe()
        )
        self.assertEqual(snapshot[PLUGIN_LINK].kind, "link", result.describe())
        self.assertEqual(
            os.path.realpath(sandbox.readlink(PLUGIN_LINK)),
            os.path.realpath(str(sandbox.path(PLUGIN_SOURCE))),
            result.describe(),
        )
        source = sandbox.read_text(PLUGIN_LINK)
        for signal in OPENCODE_SIGNALS:
            self.assertIn(signal, source, f"{signal}\n{result.describe()}")
        self.assertIn(f'"{QUESTION_TOOL}"', source, result.describe())
        self.assertIn("session_id", source, result.describe())
        for token in PLUGIN_SOURCE_TOKENS:
            self.assertIn(token, source, f"{token}\n{result.describe()}")
        for option in PLUGIN_SPAWN_OPTIONS:
            self.assertIn(option, source, f"{option}\n{result.describe()}")
        self.assertMissing(sandbox, HOME_CONFIG_FILE, result)
        self.assertOnStdout(
            "OpenCode plugins load at service start;"
            " run 'opencode service restart' after changing plugin code.",
            result,
        )

        with self.subTest(phase="dry-run into a fresh home"):
            fresh = self.sandbox()
            before = fresh.snapshot()
            dry = fresh.run(["setup", "link", "opencode,claude,codex", "--dry-run"])
            self.assertExit(dry, 0)
            self.assertOnStdout(
                f"Would link (agent-events): {fresh.path(EVENTS_LINK)}", dry
            )
            self.assertNotIn("opencode service restart", dry.stdout, dry.describe())
            fresh.assert_unchanged(before)

        with self.subTest(phase="foreign regular file at the script path"):
            foreign = "mine\n"
            sandbox.remove(EVENTS_LINK)
            sandbox.write_text(EVENTS_LINK, foreign)
            relink = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(relink, 0)
            self.assertEqual(
                sandbox.read_text(f"{EVENTS_LINK}{BACKUP_SUFFIX}"),
                foreign,
                relink.describe(),
            )
            self.assertEqual(
                sandbox.snapshot()[EVENTS_LINK].kind, "link", relink.describe()
            )
            self.assertEqual(
                os.path.realpath(sandbox.readlink(EVENTS_LINK)),
                os.path.realpath(str(sandbox.path(SCRIPT_SOURCE))),
                relink.describe(),
            )

    def test_t0306_installed_command_never_fails(self) -> None:
        """T-0306: the installed hook command exits 0 and prints nothing."""
        sandbox = self.sandbox()
        installed = sandbox.run(
            ["setup", "link", "opencode,claude,codex", "--host", HOST]
        )
        self.assertExit(installed, 0)
        commands = hook_commands(sandbox)
        self.assertEqual(
            len(commands),
            len(CLAUDE_HOOK_EVENTS) + len(CODEX_HOOK_EVENTS),
            installed.describe(),
        )
        self.assertExists(sandbox, EVENTS_LINK, installed)

        # `python3` dropped from the command's own PATH: the sandbox tool set
        # always carries python3, so the phase narrows PATH to an empty dir.
        with self.subTest(phase="python3 absent from PATH"):
            sandbox.write_text(f"{EMPTY_BIN}/note.txt", "no tools here\n")
            path = shlex.quote(str(sandbox.path(EMPTY_BIN)))
            before = sandbox.snapshot()
            for hook in commands:
                result = sandbox.run(["bash", "-c", f"PATH={path} {hook}"])
                self.assertExit(result, 0)
                self.assertSilent(result)
            sandbox.assert_unchanged(before)

        with self.subTest(phase="python3 exits 2"):
            sandbox.write_text("bin/python3", "#!/bin/sh\nexit 2\n")
            sandbox.chmod("bin/python3", EXECUTABLE)
            before = sandbox.snapshot()
            for hook in commands:
                result = sandbox.run(["bash", "-c", hook])
                self.assertExit(result, 0)
                self.assertSilent(result)
            sandbox.assert_unchanged(before)

        with self.subTest(phase="script symlink absent"):
            sandbox.remove("bin/python3")
            sandbox.remove(EVENTS_LINK)
            before = sandbox.snapshot()
            for hook in commands:
                result = sandbox.run(["bash", "-c", hook])
                self.assertExit(result, 0)
                self.assertSilent(result)
            sandbox.assert_unchanged(before)

    def test_t0307_home_fallback_for_state_and_config(self) -> None:
        """T-0307: an unset or empty XDG base falls back to `$HOME`."""
        sandbox = self.sandbox()
        log = log_path(sandbox, "home.txt")
        script = hook_script(
            sandbox, "home.sh", LOGGER_BODY.format(name="home", log=log, status=0)
        )
        sandbox.write_text(
            HOME_CONFIG_FILE,
            json.dumps({"scripts": {"agent.stop": [{"cmd": [script]}]}}) + "\n",
        )
        relpath = f"{HOME_STATE_DIR}/claude-s1.jsonl"
        for phase, env in (("unset", NO_XDG), ("empty", EMPTY_XDG)):
            with self.subTest(phase=phase):
                result = emit(
                    sandbox,
                    "claude",
                    "Stop",
                    {"session_id": "s1", "cwd": "/work/p"},
                    env=env,
                )
                self.assertExit(result, 0)
                self.assertSilent(result)
                self.assertExists(sandbox, relpath, result)
                self.assertEqual(
                    len(records(sandbox, relpath)),
                    1 if phase == "unset" else 2,
                    result.describe(),
                )
                self.assertEqual(
                    runs(log_lines(sandbox, "home.txt")),
                    ["home"] if phase == "unset" else ["home", "home"],
                    result.describe(),
                )
        written = records(sandbox, relpath)
        self.assertEqual(written[-1]["event"], "agent.stop", relpath)

    # -- clearing signals -------------------------------------------------

    def test_t0308_clearing_signals_resume_the_session(self) -> None:
        """T-0308: each clearing signal writes turn.resume and shows WORKING."""
        sandbox = self.sandbox()
        ask_questions = {
            "questions": [{"header": "H", "question": "Which?", "options": []}]
        }
        cases = (
            (
                "clear-claude",
                "claude",
                "PreToolUse",
                {"tool_name": "AskUserQuestion", "tool_input": ask_questions},
                "NEEDS-ANSWER",
                "claude",
                "PostToolUse",
            ),
            (
                "clear-codex",
                "claude",
                "PermissionRequest",
                {"tool_name": "Bash"},
                "NEEDS-APPROVAL",
                "codex",
                "PostToolUse",
            ),
            (
                "clear-permission",
                "opencode",
                "agent.ask",
                {"data": ask_questions},
                "NEEDS-ANSWER",
                "opencode",
                "turn.resume",
            ),
            (
                "clear-form-replied",
                "opencode",
                "agent.ask",
                {"data": ask_questions},
                "NEEDS-ANSWER",
                "opencode",
                "turn.resume",
            ),
            (
                "clear-form-cancelled",
                "opencode",
                "agent.ask",
                {"data": ask_questions},
                "NEEDS-ANSWER",
                "opencode",
                "turn.resume",
            ),
        )
        for (
            session,
            need_tool,
            need_signal,
            need_payload,
            need_state,
            clear_tool,
            clear_signal,
        ) in cases:
            with self.subTest(session=session):
                payload = dict(need_payload, session_id=session)
                asked = emit(sandbox, need_tool, need_signal, payload)
                self.assertExit(asked, 0)
                self.assertSilent(asked)
                self.assertEqual(
                    states(sandbox)[session], need_state, asked.describe()
                )
                cleared = emit(
                    sandbox,
                    clear_tool,
                    clear_signal,
                    {"session_id": session, "tool_name": "Bash"},
                )
                self.assertExit(cleared, 0)
                self.assertSilent(cleared)
                relpath = state_file(
                    sandbox, f"{clear_tool}-{session}.jsonl"
                )
                last = records(sandbox, relpath)[-1]
                self.assertEqual(last["event"], "turn.resume", cleared.describe())
                self.assertEqual(last["data"], {}, cleared.describe())
                current = states(sandbox)
                self.assertEqual(current[session], "WORKING", cleared.describe())
                self.assertNotIn(
                    need_state, set(current.values()), cleared.describe()
                )

    # -- hook scripts and config ------------------------------------------

    def test_t0309_hook_scripts_and_overlay_config_links(self) -> None:
        """T-0309: hook scripts and the overlay event config link correctly."""
        with self.subTest(state="A"):
            sandbox = self.sandbox()
            sandbox.write_text("repo/hooks/notify.sh", STUB_BODY)
            sandbox.chmod("repo/hooks/notify.sh", EXECUTABLE)
            sandbox.write_text(OVERLAY_HOOK, STUB_BODY)
            sandbox.chmod(OVERLAY_HOOK, EXECUTABLE)
            sandbox.write_text(OVERLAY_CONFIG, "{}\n")
            result = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(result, 0)
            snapshot = sandbox.snapshot()
            self.assertEqual(snapshot[HOME_CONFIG_DIR].kind, "dir", result.describe())
            self.assertEqual(snapshot[HOOKS_DIR].kind, "dir", result.describe())
            repo_hook = f"{HOOKS_DIR}/notify.sh"
            overlay_hook = f"{HOOKS_DIR}/log.sh"
            self.assertEqual(snapshot[repo_hook].kind, "link", result.describe())
            self.assertEqual(
                os.path.realpath(sandbox.readlink(repo_hook)),
                os.path.realpath(str(sandbox.path("repo/hooks/notify.sh"))),
                result.describe(),
            )
            self.assertEqual(snapshot[overlay_hook].kind, "link", result.describe())
            self.assertEqual(
                os.path.realpath(sandbox.readlink(overlay_hook)),
                os.path.realpath(str(sandbox.path(OVERLAY_HOOK))),
                result.describe(),
            )
            self.assertEqual(
                snapshot[HOME_CONFIG_FILE].kind, "link", result.describe()
            )
            self.assertEqual(
                os.path.realpath(sandbox.readlink(HOME_CONFIG_FILE)),
                os.path.realpath(str(sandbox.path(OVERLAY_CONFIG))),
                result.describe(),
            )
            self.assertEqual(
                snapshot[HOME_DEFAULTS_FILE].kind, "link", result.describe()
            )
            self.assertEqual(
                os.path.realpath(sandbox.readlink(HOME_DEFAULTS_FILE)),
                os.path.realpath(str(sandbox.path(REPO_EVENTS_CONFIG))),
                result.describe(),
            )
            self.assertMissing(sandbox, f"{HOOKS_DIR}/agent-events.json", result)

        with self.subTest(state="B"):
            sandbox = self.sandbox()
            sandbox.write_text("repo/hooks/notify.sh", STUB_BODY)
            sandbox.chmod("repo/hooks/notify.sh", EXECUTABLE)
            sandbox.write_text(
                f"{CUSTOM_DIR}/hooks/notify.sh", STUB_BODY
            )
            sandbox.chmod(f"{CUSTOM_DIR}/hooks/notify.sh", EXECUTABLE)
            before = sandbox.snapshot()
            result = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(result, 1)
            self.assertOnStderr("Custom hook name collision: notify.sh", result)
            sandbox.assert_unchanged(before)

        with self.subTest(state="C"):
            sandbox = self.sandbox()
            sandbox.write_text(CUSTOM_PROMPT, "note\n")
            sandbox.symlink(HOME_CONFIG_FILE, str(sandbox.path(OVERLAY_CONFIG)))
            result = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(result, 0)
            self.assertMissing(sandbox, HOME_CONFIG_FILE, result)
            self.assertEqual(
                sandbox.snapshot()[HOME_DEFAULTS_FILE].kind,
                "link",
                result.describe(),
            )

        with self.subTest(state="D"):
            sandbox = self.sandbox()
            sandbox.write_text(HOME_CONFIG_FILE, '{"scripts": {}}\n')
            result = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(result, 0)
            self.assertEqual(
                sandbox.read_text(HOME_CONFIG_FILE),
                '{"scripts": {}}\n',
                result.describe(),
            )
            self.assertEqual(
                sandbox.snapshot()[HOME_CONFIG_FILE].kind,
                "file",
                result.describe(),
            )

        with self.subTest(state="E"):
            sandbox = self.sandbox()
            sandbox.write_text(OVERLAY_HOOK, STUB_BODY)
            sandbox.chmod(OVERLAY_HOOK, EXECUTABLE)
            sandbox.write_text(f"{CUSTOM_DIR}/hooks/agent-events.json", "{}\n")
            result = sandbox.run(["setup", "link", "opencode,claude,codex"])
            self.assertExit(result, 0)
            self.assertMissing(sandbox, f"{HOOKS_DIR}/agent-events.json", result)
            self.assertEqual(
                sandbox.snapshot()[HOME_DEFAULTS_FILE].kind,
                "link",
                result.describe(),
            )

        with self.subTest(phase="dry run"):
            sandbox = self.sandbox()
            sandbox.write_text("repo/hooks/notify.sh", STUB_BODY)
            sandbox.chmod("repo/hooks/notify.sh", EXECUTABLE)
            sandbox.write_text(OVERLAY_HOOK, STUB_BODY)
            sandbox.chmod(OVERLAY_HOOK, EXECUTABLE)
            sandbox.write_text(OVERLAY_CONFIG, "{}\n")
            before = sandbox.snapshot()
            result = sandbox.run(
                ["setup", "link", "opencode,claude,codex", "--dry-run"]
            )
            self.assertExit(result, 0)
            for line in (
                f"Would link (agent-events): {sandbox.path(EVENTS_LINK)}",
                f"Would link (agent-events): {sandbox.path(HOOKS_DIR)}/notify.sh",
                f"Would link (agent-events): {sandbox.path(HOOKS_DIR)}/log.sh",
                f"Would link (agent-events): {sandbox.path(HOME_DEFAULTS_FILE)}",
                f"Would link (agent-events): {sandbox.path(HOME_CONFIG_FILE)}",
            ):
                self.assertOnStdout(line, result)
            sandbox.assert_unchanged(before)

        with self.subTest(phase="render leaves the config dir alone"):
            sandbox = self.sandbox()
            result = sandbox.run(["setup", "render", "--host", HOST])
            self.assertExit(result, 0)
            self.assertMissing(sandbox, HOME_CONFIG_DIR, result)
            sandbox.write_text(HOME_CONFIG_FILE, '{"scripts": {}}\n')
            before = sandbox.snapshot()
            again = sandbox.run(["setup", "render", "--host", HOST, "--check"])
            self.assertExit(again, 0)
            sandbox.assert_unchanged(before)

    def test_t0310_command_resolution_order(self) -> None:
        """T-0310: a bare name prefers the hooks dir, then PATH; `/bin/sh` stays."""
        sandbox = self.sandbox()
        env = {"XDG_STATE_HOME": str(sandbox.path(STATE_HOME)), "XDG_CONFIG_HOME": None}
        log = log_path(sandbox, "resolve.txt")
        sandbox.write_text(
            f"{HOOKS_DIR}/notify.sh",
            ARGV_BODY.format(name="notify", log=log),
        )
        sandbox.chmod(f"{HOOKS_DIR}/notify.sh", EXECUTABLE)
        sandbox.write_text(
            "bin/log.sh", ARGV_BODY.format(name="log", log=log)
        )
        sandbox.chmod("bin/log.sh", EXECUTABLE)
        # Not executable: only `/bin/sh <script>` can run it.
        sandbox.write_text(
            f"{SCRATCH}/absolute.sh", SHELL_BODY.format(name="absolute", log=log)
        )
        absolute = str(sandbox.path(f"{SCRATCH}/absolute.sh"))
        sandbox.write_text(
            HOME_CONFIG_FILE,
            json.dumps(
                {
                    "scripts": {
                        "agent.stop": [
                            {"cmd": ["notify.sh"]},
                            {"cmd": ["log.sh"]},
                            {"cmd": ["/bin/sh", absolute]},
                        ]
                    }
                }
            )
            + "\n",
        )
        path_before = sandbox.env()["PATH"]
        result = emit(
            sandbox, "claude", "Stop", {"session_id": "s1", "cwd": "/work/p"}, env=env
        )
        self.assertExit(result, 0)
        self.assertSilent(result)
        lines = log_lines(sandbox, "resolve.txt")
        self.assertEqual(runs(lines), ["notify", "log", "absolute"], result.describe())
        pairs = log_pairs(lines)
        self.assertEqual(
            pairs.get("argv"),
            f"{sandbox.path(HOOKS_DIR)}/notify.sh ",
            result.describe(),
        )
        self.assertIn(
            f"argv={sandbox.path('bin/log.sh')} ",
            lines,
            result.describe(),
        )
        record_text = sandbox.read_text(state_file(sandbox, "claude-s1.jsonl"))
        self.assertEqual(
            pairs.get("stdin"), record_text.rstrip("\n"), result.describe()
        )
        self.assertEqual(sandbox.env()["PATH"], path_before, result.describe())

    # -- shipped notify hook ---------------------------------------------

    def test_t0311_notify_hook_backends(self) -> None:
        """T-0311: notify.sh composes tool, project, and title; honours the override."""
        sandbox = self.sandbox()
        log = str(sandbox.path("tmp/notify.txt"))
        sandbox.write_text(
            "bin/notify-send",
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {shlex.quote(log)}\n",
        )
        sandbox.chmod("bin/notify-send", EXECUTABLE)
        sandbox.write_text(
            "bin/git",
            "#!/bin/sh\nprintf '%s\\n' /srv/repo/claude-worker\n",
        )
        sandbox.chmod("bin/git", EXECUTABLE)
        redirect = shlex.quote(str(sandbox.path(STDIN_FILE)))

        def notify(record: object) -> harness.RunResult:
            text = record if isinstance(record, str) else json.dumps(record)
            sandbox.write_text(STDIN_FILE, text)
            return sandbox.run(["bash", "-c", f"bash hooks/notify.sh < {redirect}"])

        def logged() -> list[str]:
            return sandbox.read_text("tmp/notify.txt").splitlines()

        # ask: tool — label, project from the git root, chat title, question body.
        ask = {
            "event": "agent.ask",
            "tool": "claude",
            "cwd": "/work/p/sub",
            "title": "Add notification context",
            "data": {"questions": [{"header": "Scope", "question": "Which tools?"}]},
        }
        result = notify(ask)
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertEqual(
            logged()[-1],
            "--app-name agent-events -- Claude Code — Needs answer"
            " — claude-worker · Add notification context Which tools?",
            result.describe(),
        )

        # stop: project from the cwd basename without git, chat title as body.
        sandbox.remove("bin/git")
        stop = {
            "event": "agent.stop",
            "tool": "opencode",
            "cwd": "/work/p",
            "title": "Add notification context",
            "data": {"outcome": "ok"},
        }
        result = notify(stop)
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertEqual(
            logged()[-1],
            "--app-name agent-events -- OpenCode — Stopped — p Add notification context",
            result.describe(),
        )

        # permission: approval label, tool name and cwd in the body.
        permission = {
            "event": "permission.ask",
            "tool": "codex",
            "cwd": "/work/p",
            "data": {"tool": "Bash"},
        }
        result = notify(permission)
        self.assertExit(result, 0)
        self.assertSilent(result)
        self.assertEqual(
            logged()[-1],
            "--app-name agent-events -- Codex — Needs approval — p Bash: /work/p",
            result.describe(),
        )

        # The override and a malformed record leave the log unchanged.
        before = logged()
        sandbox.write_text(STDIN_FILE, json.dumps(ask))
        quiet = sandbox.run(
            ["bash", "-c", f"bash hooks/notify.sh < {redirect}"],
            env={"AGENT_NOTIFY_BACKEND": "none"},
        )
        self.assertExit(quiet, 0)
        self.assertSilent(quiet)
        self.assertEqual(logged(), before, quiet.describe())

        bad = notify("not json")
        self.assertExit(bad, 0)
        self.assertSilent(bad)
        self.assertEqual(logged(), before, bad.describe())

    # -- default and user config merge ------------------------------------

    def test_t0312_default_config_merge(self) -> None:
        """T-0312: defaults.json and config.json merge per event, defaults first."""
        sandbox = self.sandbox()
        payload = {"session_id": "s1", "cwd": "/work/p"}
        shipped = sandbox.read_text(REPO_EVENTS_CONFIG)
        sandbox.write_text(DEFAULTS_FILE, shipped)

        def install_stubs(phase: str) -> str:
            log_name = f"merge-{phase}.txt"
            sandbox.write_text(f"{SCRATCH}/{log_name}", "")
            log = log_path(sandbox, log_name)
            for filename, name in (("notify.sh", "notify"), ("log.sh", "log")):
                relpath = f"{CONFIG_DIR}/hooks/{filename}"
                sandbox.write_text(
                    relpath, LOGGER_BODY.format(name=name, log=log, status=0)
                )
                sandbox.chmod(relpath, EXECUTABLE)
            return log_name

        # A: the shipped default alone runs notify.sh; no config.json needed.
        with self.subTest(state="A"):
            self.assertEqual(
                json.loads(shipped).get("scripts"),
                {
                    "agent.stop": [{"cmd": ["notify.sh"]}],
                    "agent.ask": [{"cmd": ["notify.sh"]}],
                    "permission.ask": [{"cmd": ["notify.sh"]}],
                },
                shipped,
            )
            log_name = install_stubs("a")
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(runs(log_lines(sandbox, log_name)), ["notify"])

        # B: a user entry for the same event runs after the default entry.
        with self.subTest(state="B"):
            log_name = install_stubs("b")
            write_config(sandbox, {"scripts": {"agent.stop": [{"cmd": ["log.sh"]}]}})
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(
                runs(log_lines(sandbox, log_name)), ["notify", "log"], run.describe()
            )

        # C: a malformed config.json is ignored whole; the default still runs.
        with self.subTest(state="C"):
            log_name = install_stubs("c")
            sandbox.write_text(CONFIG_FILE, "not json")
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(runs(log_lines(sandbox, log_name)), ["notify"])

        # D: a malformed defaults.json is ignored whole; the user config still runs.
        with self.subTest(state="D"):
            log_name = install_stubs("d")
            sandbox.write_text(DEFAULTS_FILE, "not json")
            write_config(sandbox, {"scripts": {"agent.stop": [{"cmd": ["log.sh"]}]}})
            run = emit(sandbox, "claude", "Stop", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(runs(log_lines(sandbox, log_name)), ["log"])

        # E: the user total budget wins over the default budget.
        with self.subTest(state="E"):
            log_name = install_stubs("e")
            defaults_doc = json.loads(shipped)
            defaults_doc["total_timeout_s"] = DEFAULTS_TOTAL_TIMEOUT_S
            sandbox.write_text(DEFAULTS_FILE, json.dumps(defaults_doc))
            slow = ["python3", "-c", f"import time; time.sleep({SLEEP_SECONDS})"]
            write_config(
                sandbox,
                {
                    "total_timeout_s": TOTAL_TIMEOUT_S,
                    "scripts": {
                        "agent.stop": [
                            {"cmd": slow, "timeout_s": SLEEP_SECONDS},
                            {"cmd": ["log.sh"]},
                        ]
                    },
                },
            )
            started = time.monotonic()
            run = emit(sandbox, "claude", "Stop", payload)
            elapsed = time.monotonic() - started
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertLess(elapsed, KILL_SLACK_S, run.describe())
            self.assertGreaterEqual(elapsed, KILL_FLOOR_S, run.describe())
            self.assertEqual(runs(log_lines(sandbox, log_name)), ["notify"])

        # F: an event only in config.json runs without a default entry.
        with self.subTest(state="F"):
            log_name = install_stubs("f")
            sandbox.write_text(DEFAULTS_FILE, shipped)
            write_config(sandbox, {"scripts": {"turn.start": [{"cmd": ["log.sh"]}]}})
            run = emit(sandbox, "claude", "UserPromptSubmit", payload)
            self.assertExit(run, 0)
            self.assertSilent(run)
            self.assertEqual(runs(log_lines(sandbox, log_name)), ["log"])

