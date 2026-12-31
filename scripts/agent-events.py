#!/usr/bin/env python3
"""Append AI tool hook events to a per-session log and show the session monitor.

OpenCode, Claude Code, and Codex CLI hooks call `emit` with the tool name, the
native signal name, and one JSON payload on stdin. `emit` maps the signal to a
canonical event, appends one record line to the session's state file, and runs
the user scripts the config maps to that event. `monitor` prints the latest
state of every session from those files.

The tool-facing path is fail-open: every internal error exits 0 with nothing on
stdout or stderr. Only CLI misuse exits 2.

Design: docs/requirements/features/agent-events.md; contracts IF-0007 and
IF-0008 in docs/contracts/cli.md, IF-0009 in docs/contracts/schemas.md.

Requires Python 3.11+.

Usage:
    agent-events.py emit --tool <opencode|claude|codex> --event <signal>
    agent-events.py monitor [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOLS = ("opencode", "claude", "codex")
CANONICAL_EVENTS = (
    "session.start",
    "turn.start",
    "turn.resume",
    "agent.stop",
    "agent.ask",
    "permission.ask",
    "session.end",
)
OUTCOMES = ("ok", "failed", "interrupted")
DEFAULT_OUTCOME = "ok"

SCHEMA_VERSION = 1
MAX_LINE_BYTES = 8192
MAX_QUESTIONS = 10
MAX_OPTIONS = 10
MAX_STRING_CHARS = 200
MAX_SESSION_CHARS = 100
MIN_TIMEOUT_S = 1
MAX_TIMEOUT_S = 60
DEFAULT_TOTAL_TIMEOUT_S = 10
DEFAULT_SCRIPT_TIMEOUT_S = 5

STALE_AFTER_S = 900
PRUNE_AGE_S = 7 * 24 * 60 * 60
MONITOR_TAIL_BYTES = 64 * 1024

STATE_SUBDIR = "agent-events"
CONFIG_SUBDIR = "agent-events"
DEFAULTS_FILENAME = "defaults.json"
CONFIG_FILENAME = "config.json"
HOOKS_SUBDIR = "hooks"
STATE_GLOB = "*.jsonl"
STATE_SUFFIX = ".jsonl"
STATE_DIR_MODE = 0o700
STATE_FILE_MODE = 0o600
STATE_HOME_ENV = "XDG_STATE_HOME"
CONFIG_HOME_ENV = "XDG_CONFIG_HOME"
HOME_STATE_PARTS = (".local", "state")
HOME_CONFIG_PARTS = (".config",)

UNKNOWN_SESSION = "unknown"
SESSION_INVALID_CHARS = re.compile(r"[^A-Za-z0-9._-]")
SESSION_REPLACEMENT = "_"

ENV_TOOL = "AGENT_EVENTS_TOOL"
ENV_EVENT = "AGENT_EVENTS_EVENT"
ENV_SESSION = "AGENT_EVENTS_SESSION"

# Native hook names shared by Claude Code and Codex CLI.
NATIVE_SIMPLE_EVENTS = {
    "UserPromptSubmit": "turn.start",
    "PostToolUse": "turn.resume",
    "SessionEnd": "session.end",
}
NATIVE_STOP_OUTCOMES = {
    "Stop": "ok",
    "StopFailure": "failed",
    "Interrupt": "interrupted",
}
NATIVE_ASK_TOOLS = {
    "claude": "AskUserQuestion",
    "codex": "request_user_input",
}
SESSION_START_SOURCES = ("startup", "resume", "fork")

STATE_NEEDS_APPROVAL = "NEEDS-APPROVAL"
STATE_NEEDS_ANSWER = "NEEDS-ANSWER"
STATE_WORKING = "WORKING"
STATE_FAILED = "FAILED"
STATE_STOPPED = "STOPPED"
STATE_STALE = "STALE"
STATE_ENDED = "ENDED"
STATE_ORDER = (
    STATE_NEEDS_APPROVAL,
    STATE_NEEDS_ANSWER,
    STATE_WORKING,
    STATE_FAILED,
    STATE_STOPPED,
    STATE_STALE,
    STATE_ENDED,
)
EVENT_STATES = {
    "permission.ask": STATE_NEEDS_APPROVAL,
    "agent.ask": STATE_NEEDS_ANSWER,
    "turn.start": STATE_WORKING,
    "turn.resume": STATE_WORKING,
    "session.start": STATE_WORKING,
    "session.end": STATE_ENDED,
}

COLUMN_STATE = "STATE"
COLUMN_TOOL = "TOOL"
COLUMN_SESSION = "SESSION"
COLUMN_AGE = "AGE"
COLUMN_DIR = "DIR"
COLUMN_TITLE = "TITLE"
HEADER_COLUMNS = (
    COLUMN_STATE,
    COLUMN_TOOL,
    COLUMN_SESSION,
    COLUMN_AGE,
    COLUMN_DIR,
    COLUMN_TITLE,
)
COLUMN_WIDTHS = {
    COLUMN_STATE: 14,
    COLUMN_TOOL: 8,
    COLUMN_SESSION: 8,
    COLUMN_AGE: 5,
    COLUMN_DIR: 40,
    COLUMN_TITLE: 40,
}
LAST_COLUMN = COLUMN_TITLE
COLUMN_SEP = "  "
SESSION_DISPLAY_CHARS = 8
TRUNCATION_MARK = "…"
EMPTY_CELL = "-"
NO_SESSIONS_TEXT = "no sessions"
SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400

EXIT_OK = 0
EXIT_USAGE = 2


@dataclass(frozen=True)
class CanonicalEvent:
    event: str
    data: dict[str, Any]


@dataclass(frozen=True)
class ScriptEntry:
    cmd: tuple[str, ...]
    timeout_s: int


@dataclass(frozen=True)
class ScriptConfig:
    total_timeout_s: int
    scripts: dict[str, tuple[ScriptEntry, ...]]


@dataclass(frozen=True)
class FileConfig:
    total_timeout_s: int | None
    scripts: dict[str, tuple[ScriptEntry, ...]]


@dataclass(frozen=True)
class MonitorRow:
    state: str
    tool: str | None
    session_id: str
    ts: int
    age_s: int
    cwd: str | None
    title: str | None
    event: str
    data: dict[str, Any]


def _optional_string(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value[:MAX_STRING_CHARS]
    return None


def _cap_string(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value[:MAX_STRING_CHARS]


def _normalise_options(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    options: list[str] = []
    for item in raw[:MAX_OPTIONS]:
        if isinstance(item, str):
            options.append(_cap_string(item))
        elif isinstance(item, dict):
            label = item.get("label")
            options.append(_cap_string(label) if isinstance(label, str) else "")
        else:
            options.append("")
    return options


def _normalise_questions(raw: Any, use_prompt: bool) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    questions: list[dict[str, Any]] = []
    for item in raw[:MAX_QUESTIONS]:
        if not isinstance(item, dict):
            questions.append({"header": "", "question": "", "options": []})
            continue
        header = _cap_string(item.get("header"))
        if use_prompt:
            prompt = item.get("prompt")
            if isinstance(prompt, str):
                question = _cap_string(prompt)
            else:
                question = _cap_string(item.get("question"))
        else:
            question = _cap_string(item.get("question"))
        questions.append(
            {
                "header": header,
                "question": question,
                "options": _normalise_options(item.get("options")),
            }
        )
    return questions


def _map_opencode(signal: str, payload: dict[str, Any]) -> CanonicalEvent | None:
    if signal not in CANONICAL_EVENTS:
        return None
    raw_data = payload.get("data")
    data_obj = raw_data if isinstance(raw_data, dict) else {}
    if signal == "agent.ask":
        return CanonicalEvent(
            signal, {"questions": _normalise_questions(data_obj.get("questions"), True)}
        )
    if signal == "agent.stop":
        outcome = data_obj.get("outcome")
        if outcome not in OUTCOMES:
            outcome = DEFAULT_OUTCOME
        return CanonicalEvent(signal, {"outcome": outcome})
    if signal == "permission.ask":
        tool_name = data_obj.get("tool")
        return CanonicalEvent(
            signal, {"tool": _cap_string(tool_name) if isinstance(tool_name, str) else None}
        )
    return CanonicalEvent(signal, {})


def _map_native(
    tool: str, signal: str, payload: dict[str, Any]
) -> CanonicalEvent | None:
    if signal == "SessionStart":
        if payload.get("source") not in SESSION_START_SOURCES:
            return None
        return CanonicalEvent("session.start", {})
    if signal in NATIVE_SIMPLE_EVENTS:
        return CanonicalEvent(NATIVE_SIMPLE_EVENTS[signal], {})
    if signal in NATIVE_STOP_OUTCOMES:
        return CanonicalEvent("agent.stop", {"outcome": NATIVE_STOP_OUTCOMES[signal]})
    if signal == "PreToolUse":
        if payload.get("tool_name") != NATIVE_ASK_TOOLS[tool]:
            return None
        tool_input = payload.get("tool_input")
        input_obj = tool_input if isinstance(tool_input, dict) else {}
        return CanonicalEvent(
            "agent.ask",
            {"questions": _normalise_questions(input_obj.get("questions"), False)},
        )
    if signal == "PermissionRequest":
        tool_name = payload.get("tool_name")
        return CanonicalEvent(
            "permission.ask",
            {"tool": _cap_string(tool_name) if isinstance(tool_name, str) else None},
        )
    return None


def map_signal(
    tool: str, signal: str, payload: dict[str, Any]
) -> CanonicalEvent | None:
    if tool not in TOOLS:
        return None
    if tool == "opencode":
        return _map_opencode(signal, payload)
    return _map_native(tool, signal, payload)


def _session_id(payload: dict[str, Any]) -> str:
    value = payload.get("session_id")
    if isinstance(value, str) and value:
        return value[:MAX_STRING_CHARS]
    return UNKNOWN_SESSION


def build_record(tool: str, mapped: CanonicalEvent, payload: dict[str, Any]) -> dict[str, Any]:
    if tool == "opencode":
        parent_id = _optional_string(payload.get("parent_id"))
        title = _optional_string(payload.get("title"))
    else:
        parent_id = None
        title = _optional_string(payload.get("session_title"))
    return {
        "v": SCHEMA_VERSION,
        "ts": int(time.time()),
        "tool": tool,
        "event": mapped.event,
        "session_id": _session_id(payload),
        "parent_id": parent_id,
        "cwd": _optional_string(payload.get("cwd")),
        "title": title,
        "data": mapped.data,
    }


def _encode_line(record: dict[str, Any]) -> bytes:
    text = json.dumps(record, separators=(",", ":"), ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def encode_record(record: dict[str, Any]) -> bytes | None:
    line = _encode_line(record)
    if len(line) <= MAX_LINE_BYTES:
        return line
    data = record.get("data")
    questions = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(questions, list):
        return None
    while questions and len(line) > MAX_LINE_BYTES:
        questions.pop()
        line = _encode_line(record)
    if len(line) <= MAX_LINE_BYTES:
        return line
    return None


def sanitise_session(session_id: str) -> str:
    cleaned = SESSION_INVALID_CHARS.sub(SESSION_REPLACEMENT, session_id)
    cleaned = cleaned[:MAX_SESSION_CHARS]
    return cleaned or UNKNOWN_SESSION


def _xdg_base(env_var: str, home_parts: tuple[str, ...]) -> Path:
    value = os.environ.get(env_var, "")
    if value:
        return Path(value)
    return Path.home().joinpath(*home_parts)


def resolve_state_dir() -> Path:
    return _xdg_base(STATE_HOME_ENV, HOME_STATE_PARTS) / STATE_SUBDIR


def resolve_config_dir() -> Path:
    return _xdg_base(CONFIG_HOME_ENV, HOME_CONFIG_PARTS) / CONFIG_SUBDIR


def append_line(path: Path, line: bytes) -> bool:
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    fd = os.open(path, flags, STATE_FILE_MODE)
    try:
        written = os.write(fd, line)
    finally:
        os.close(fd)
    return written == len(line)


def prune_state(state_dir: Path, now: float) -> None:
    cutoff = now - PRUNE_AGE_S
    try:
        entries = list(state_dir.iterdir())
    except OSError:
        return
    for entry in entries:
        if not entry.name.endswith(STATE_SUFFIX):
            continue
        try:
            if entry.is_file() and entry.stat().st_mtime < cutoff:
                entry.unlink()
        except OSError:
            continue


def _valid_timeout(value: Any) -> bool:
    if type(value) is not int:
        return False
    return MIN_TIMEOUT_S <= value <= MAX_TIMEOUT_S


def _parse_entry(raw: Any) -> ScriptEntry | None:
    if not isinstance(raw, dict):
        return None
    cmd_raw = raw.get("cmd")
    if not isinstance(cmd_raw, list) or not cmd_raw:
        return None
    if not all(isinstance(part, str) for part in cmd_raw):
        return None
    timeout = raw.get("timeout_s", DEFAULT_SCRIPT_TIMEOUT_S)
    if not _valid_timeout(timeout):
        return None
    return ScriptEntry(tuple(cmd_raw), timeout)


def _load_file_config(path: Path) -> FileConfig | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    total: int | None = None
    if "total_timeout_s" in raw:
        value = raw["total_timeout_s"]
        if not _valid_timeout(value):
            return None
        total = value
    scripts: dict[str, tuple[ScriptEntry, ...]] = {}
    scripts_raw = raw.get("scripts")
    if isinstance(scripts_raw, dict):
        for event_name, entries_raw in scripts_raw.items():
            if event_name not in CANONICAL_EVENTS:
                continue
            if not isinstance(entries_raw, list):
                continue
            entries: list[ScriptEntry] = []
            for entry_raw in entries_raw:
                entry = _parse_entry(entry_raw)
                if entry is not None:
                    entries.append(entry)
            scripts[event_name] = tuple(entries)
    return FileConfig(total, scripts)


def load_config(config_dir: Path) -> ScriptConfig:
    defaults = _load_file_config(config_dir / DEFAULTS_FILENAME)
    user = _load_file_config(config_dir / CONFIG_FILENAME)
    total = DEFAULT_TOTAL_TIMEOUT_S
    merged: dict[str, tuple[ScriptEntry, ...]] = {}
    for file_config in (defaults, user):
        if file_config is None:
            continue
        if file_config.total_timeout_s is not None:
            total = file_config.total_timeout_s
        for event_name, entries in file_config.scripts.items():
            merged[event_name] = merged.get(event_name, ()) + entries
    return ScriptConfig(total, merged)


def resolve_argv(cmd: tuple[str, ...], config_dir: Path) -> list[str]:
    argv = list(cmd)
    first = argv[0]
    if "/" not in first:
        candidate = config_dir / HOOKS_SUBDIR / first
        try:
            exists = candidate.is_file()
        except OSError:
            exists = False
        if exists:
            argv[0] = str(candidate)
    return argv


def _run_one(
    entry: ScriptEntry,
    remaining_s: float,
    tool: str,
    canonical: str,
    session_id: str,
    record_line: bytes,
    state_dir: Path,
    config_dir: Path,
) -> None:
    argv = resolve_argv(entry.cmd, config_dir)
    env = os.environ.copy()
    env[ENV_TOOL] = tool
    env[ENV_EVENT] = canonical
    env[ENV_SESSION] = session_id
    timeout = min(entry.timeout_s, remaining_s)
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=state_dir,
            env=env,
        )
    except OSError:
        return
    try:
        proc.communicate(input=record_line, timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.communicate()
        except OSError:
            pass
    except OSError:
        proc.kill()


def run_scripts(
    tool: str,
    canonical: str,
    record_line: bytes,
    session_id: str,
    state_dir: Path,
    config_dir: Path,
) -> None:
    try:
        config = load_config(config_dir)
        entries = config.scripts.get(canonical, ())
        if not entries:
            return
        deadline = time.monotonic() + config.total_timeout_s
        for entry in entries:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            _run_one(
                entry,
                remaining,
                tool,
                canonical,
                session_id,
                record_line,
                state_dir,
                config_dir,
            )
    except Exception:
        return


def read_payload() -> dict[str, Any] | None:
    text = sys.stdin.read()
    if not text.strip():
        return {}
    try:
        decoded = json.loads(text)
    except ValueError:
        return None
    return decoded if isinstance(decoded, dict) else None


def cmd_emit(tool: str, signal: str) -> int:
    try:
        payload = read_payload()
        if payload is None:
            return EXIT_OK
        mapped = map_signal(tool, signal, payload)
        if mapped is None:
            return EXIT_OK
        record = build_record(tool, mapped, payload)
        line = encode_record(record)
        if line is None:
            return EXIT_OK
        state_dir = resolve_state_dir()
        state_dir.mkdir(mode=STATE_DIR_MODE, parents=True, exist_ok=True)
        session_id = record["session_id"]
        state_path = state_dir / (
            f"{tool}-{sanitise_session(session_id)}{STATE_SUFFIX}"
        )
        if not append_line(state_path, line):
            return EXIT_OK
        prune_state(state_dir, time.time())
        run_scripts(
            tool,
            mapped.event,
            line,
            session_id,
            state_dir,
            resolve_config_dir(),
        )
    except Exception:
        return EXIT_OK
    return EXIT_OK


def derive_state(record: dict[str, Any], now: int) -> str:
    event = record.get("event")
    if event == "agent.stop":
        data = record.get("data")
        outcome = data.get("outcome") if isinstance(data, dict) else None
        return STATE_FAILED if outcome == "failed" else STATE_STOPPED
    state = EVENT_STATES.get(event, STATE_ENDED)
    if state == STATE_WORKING:
        ts = record.get("ts")
        if type(ts) is int and now - ts > STALE_AFTER_S:
            return STATE_STALE
    return state


def _parse_record_line(raw: bytes) -> dict[str, Any] | None:
    if not raw.strip():
        return None
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    if record.get("event") not in CANONICAL_EVENTS:
        return None
    if not isinstance(record.get("session_id"), str):
        return None
    if type(record.get("ts")) is not int:
        return None
    return record


def last_valid_record(path: Path) -> dict[str, Any] | None:
    try:
        size = path.stat().st_size
    except OSError:
        return None
    # A state file holds one 8 KiB line per event and grows all day; read the
    # tail first and fall back to the whole file only when the tail is empty.
    tail = min(size, MONITOR_TAIL_BYTES)
    try:
        with path.open("rb") as handle:
            handle.seek(size - tail)
            raw = handle.read()
            if tail < size:
                first_newline = raw.find(b"\n")
                raw = raw[first_newline + 1 :] if first_newline >= 0 else b""
            record = _newest_record(raw)
            if record is not None or tail >= size:
                return record
            return _newest_record(path.read_bytes())
    except OSError:
        return None


def _newest_record(raw: bytes) -> dict[str, Any] | None:
    for line in reversed(raw.splitlines()):
        record = _parse_record_line(line)
        if record is not None:
            return record
    return None


def _row_title(event: str, data: dict[str, Any], record_title: Any) -> str | None:
    if event == "agent.ask":
        questions = data.get("questions")
        if isinstance(questions, list) and questions:
            first = questions[0]
            if isinstance(first, dict):
                question = first.get("question")
                if isinstance(question, str) and question:
                    return question
    return _optional_string(record_title)


def build_row(record: dict[str, Any], now: int) -> MonitorRow:
    ts = record["ts"]
    event = record["event"]
    raw_data = record.get("data")
    data = raw_data if isinstance(raw_data, dict) else {}
    return MonitorRow(
        state=derive_state(record, now),
        tool=_optional_string(record.get("tool")),
        session_id=record["session_id"],
        ts=ts,
        age_s=max(0, now - ts),
        cwd=_optional_string(record.get("cwd")),
        title=_row_title(event, data, record.get("title")),
        event=event,
        data=data,
    )


def collect_rows(state_dir: Path, now: int) -> list[MonitorRow]:
    try:
        paths = sorted(state_dir.glob(STATE_GLOB))
    except OSError:
        return []
    rows: list[MonitorRow] = []
    for path in paths:
        record = last_valid_record(path)
        if record is None:
            continue
        rows.append(build_row(record, now))
    rows.sort(key=lambda row: (STATE_ORDER.index(row.state), -row.ts, row.session_id))
    return rows


def format_age(age_s: int) -> str:
    if age_s < SECONDS_PER_MINUTE:
        return f"{age_s}s"
    if age_s < SECONDS_PER_HOUR:
        return f"{age_s // SECONDS_PER_MINUTE}m"
    if age_s < SECONDS_PER_DAY:
        return f"{age_s // SECONDS_PER_HOUR}h"
    return f"{age_s // SECONDS_PER_DAY}d"


def _truncate_left(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return TRUNCATION_MARK + text[-(width - 1):]


def _truncate_right(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: width - 1] + TRUNCATION_MARK


def _row_cells(row: MonitorRow) -> tuple[str, ...]:
    tool = row.tool if row.tool else EMPTY_CELL
    directory = (
        _truncate_left(row.cwd, COLUMN_WIDTHS[COLUMN_DIR])
        if row.cwd
        else EMPTY_CELL
    )
    title = (
        _truncate_right(row.title, COLUMN_WIDTHS[COLUMN_TITLE])
        if row.title
        else EMPTY_CELL
    )
    return (
        row.state,
        tool,
        row.session_id[:SESSION_DISPLAY_CHARS],
        format_age(row.age_s),
        directory,
        title,
    )


def _format_line(cells: tuple[str, ...]) -> str:
    parts: list[str] = []
    for name, cell in zip(HEADER_COLUMNS, cells):
        if name == LAST_COLUMN:
            parts.append(cell)
        else:
            parts.append(f"{cell:<{COLUMN_WIDTHS[name]}}")
    return COLUMN_SEP.join(parts)


def format_table(rows: list[MonitorRow]) -> str:
    lines = [_format_line(HEADER_COLUMNS)]
    lines.extend(_format_line(_row_cells(row)) for row in rows)
    return "\n".join(lines)


def rows_to_json(rows: list[MonitorRow]) -> list[dict[str, Any]]:
    return [
        {
            "state": row.state,
            "tool": row.tool,
            "session_id": row.session_id,
            "ts": row.ts,
            "age_s": row.age_s,
            "cwd": row.cwd,
            "title": row.title,
            "event": row.event,
            "data": row.data,
        }
        for row in rows
    ]


def cmd_monitor(as_json: bool) -> int:
    rows = collect_rows(resolve_state_dir(), int(time.time()))
    if as_json:
        print(json.dumps(rows_to_json(rows), ensure_ascii=False))
        return EXIT_OK
    if not rows:
        print(NO_SESSIONS_TEXT)
        return EXIT_OK
    print(format_table(rows))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    summary = (__doc__ or "").strip().split("\n", 1)[0]
    parser = argparse.ArgumentParser(
        prog="agent-events.py", description=summary, allow_abbrev=False
    )
    sub = parser.add_subparsers(dest="command", required=True)

    emit = sub.add_parser(
        "emit",
        allow_abbrev=False,
        help="append one event record and run the mapped scripts",
    )
    emit.add_argument(
        "--tool", required=True, choices=TOOLS, help="opencode, claude, or codex"
    )
    emit.add_argument(
        "--event",
        required=True,
        help="canonical event for opencode, native hook event for claude/codex",
    )

    monitor = sub.add_parser(
        "monitor",
        allow_abbrev=False,
        help="print the session table or a JSON array",
    )
    monitor.add_argument("--json", action="store_true", help="print a JSON array")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "emit":
            return cmd_emit(args.tool, args.event)
        return cmd_monitor(args.json)
    except BrokenPipeError:
        # `monitor | head` closes stdout early; that is not an error.
        try:
            sys.stdout.close()
        except OSError:
            pass
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
