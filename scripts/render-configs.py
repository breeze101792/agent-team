#!/usr/bin/env python3
"""Compose each AI tool's config from a general source and an optional host profile.

opencode/opencode.jsonc, claude/settings.json, and codex/config.toml are the
general sources: no provider and no model, so a tool falls back to its own
default. hosts/<NAME>.jsonc carries what only one machine knows — the models to
pull, the provider to route to, the model to select. This script checks the host
profile's structure, merges the two, validates the result, and installs it, or
reports drift against what is installed.

Every target is replaced atomically. A target that is a symlink into the repo
today is replaced by a regular file, never written through.

Every generated target says so: opencode and codex carry a marker comment as
their first line, and claude/settings.json records a `_generated` key because
JSON allows no comment. `--print-marker TOOL` prints that identifying substring,
so a caller can tell a generated target from one the user wrote.

`--check` and `--dry-run` compose every target, print a unified diff, and write
nothing at all — no target and no backup. A diff masks the value of a
credential-looking key and any string literal that starts with a known secret
prefix anywhere on the line; the installed file itself is never masked.

In install mode `--backup-if-foreign` renames a foreign regular file aside just
before it is replaced, to <target>.bak, then <target>.bak.1, <target>.bak.2, and
so on, so a later foreign install never overwrites an earlier backup; a symlink
is replaced in place and its target is left untouched, and an already generated
file gets no backup.

`--verify` loads the composed opencode config with the real `opencode` binary
before anything is installed, and fails when the binary errors or reports a
value it cannot use. The binary runs in a scratch directory used as its cwd,
with its own XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_CACHE_HOME, and XDG_STATE_HOME,
so it writes nothing into the invoking user's state.

A string in a host profile may name an environment variable as `${NAME}`, which
is replaced from the environment when the profile is loaded. Every section
expands, including nested ones; an unset or empty variable is an error that
names the profile, the key path, and the variable, never the value. The general
sources are never expanded.

A render with no host profile refuses to replace a target that was generated
from one: pass the profile's absolute path as `--host` to keep it (the error
names it), or `--host none` to downgrade deliberately.

Requires Python 3.11+ for `tomllib`.

Usage:
    render-configs.py [--host SPEC] [--repo DIR] [--custom-dir DIR]
                      [--check | --dry-run | --verify]
                      [--backup-if-foreign] [TOOL...]
    render-configs.py --pull [--host SPEC] [--repo DIR] [--custom-dir DIR]
    render-configs.py --print-target TOOL
    render-configs.py --print-marker TOOL

A standalone custom overlay folder resolves `--custom-dir`, then
`CUSTOM_LLM_DIR`, then `<repo>/../custom_llm`. When it holds an `AGENTS.md`,
the composed `developer_instructions` is the merged value (host if set, else
general), one blank line, then the trimmed overlay text, written as one TOML
string; the overlay is part of `--check` and `--dry-run` drift. Its `hosts/`
directory holds host profiles that a bare `--host NAME` reads when the repo has
no `hosts/NAME.jsonc`.

TOOL is opencode, claude, or codex; the default is all three in that order.
A host spec is `none`, an absolute path to a profile file, or a bare name
resolved `hosts/<name>.jsonc` first, then `<overlay>/hosts/<name>.jsonc`.
The generated marker names the canonical profile file: `hosts/<file>` when it
is directly under the repo's `hosts/`, else its absolute path; every `--host`
hint prints that absolute path. `--pull`
prints the host profile's pull entries. `--print-target` and `--print-marker`
print one tool's target path or generated marker and exit.

`--verify` alone composes, verifies the opencode target, and installs nothing.
With `--backup-if-foreign` it verifies, then backs up, then installs.

A host profile is checked before anything is composed. Only `pull`, `opencode`,
`claude`, and `codex` may appear at the top level; `pull` is a list of strings;
`opencode`, `claude`, and `codex` are objects holding that tool's own config
keys at any depth and win over the general source: objects merge, scalars and
arrays replace, and there is no delete syntax. `null`, non-finite numbers, and
object/non-object clashes with the general source are rejected; so are codex
arrays of objects, nested codex arrays, out-of-range codex integers, lone
surrogates in strings, and a codex value the TOML emitter cannot encode.
Shape checks remain for `opencode.model`, `opencode.provider`,
`opencode.policies`, and `claude.env`. A violation prints its path and exits 2.
A codex key that the general text cannot locate exits 2 with a hint to keep it
as its own single-line assignment or a `[table]` header.

Exit codes: 0 success, 1 drift under `--check`, 2 compose, validate, verify, or
IO error.
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SETUP_LABEL = "setup.sh"
SCRIPT_LABEL = "scripts/render-configs.py"
TOOLS = ("opencode", "claude", "codex")
SOURCE_FILES = {
    "opencode": Path("opencode/opencode.jsonc"),
    "claude": Path("claude/settings.json"),
    "codex": Path("codex/config.toml"),
}
TARGET_FILES = {
    "opencode": "~/.config/opencode/opencode.jsonc",
    "claude": "~/.claude/settings.json",
    "codex": "~/.codex/config.toml",
}
# A generated target can carry a host's credential: opencode's provider options
# may hold an apiKey or an Authorization header, claude/settings.json holds the
# auth token, and codex tables may hold `http_headers`, a bearer token, or MCP
# `env` values. Only their owner reads those.
TARGET_MODES = {"opencode": 0o600, "claude": 0o600, "codex": 0o600}
MODE_MASK = 0o777
TOML_INT_MIN = -(1 << 63)
TOML_INT_MAX = (1 << 63) - 1
HOSTS_DIR = "hosts"
HOST_SUFFIX = ".jsonc"
HOST_SPEC_SEP = "/"
HOST_SPEC_ABSOLUTE = "/"
GENERAL_ONLY = "none"
# The standalone custom overlay folder, read for the Codex prompt text and for
# bare-name host lookup in `<overlay>/hosts/`. `setup.sh` passes its resolved
# folder as --custom-dir; otherwise the environment and then the default
# sibling path decide.
CUSTOM_DIR_ENV = "CUSTOM_LLM_DIR"
CUSTOM_DIR_NAME = "custom_llm"
CUSTOM_PROMPT_NAME = "AGENTS.md"
CODEX_DEVELOPER_KEY = "developer_instructions"
CODEX_MARKER = "# @@HOST_SCALARS@@"
CODEX_NO_HOST_NOTE = (
    "# no host profile: Codex uses its own default provider and model"
)
CODEX_KEEP_HINT = (
    "keep this key as its own single-line assignment or a [table] header in"
    f" {SOURCE_FILES['codex'].as_posix()}"
)
GENERATED_KEY = "_generated"
BACKUP_SUFFIX = ".bak"
BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
TEMP_PREFIX = ".render-"
# The parts of a generated marker around the profile label: `<source> + <label>`.
MARKER_FROM = " from "
MARKER_END = " — do not edit"
# An environment reference in a host profile string.
ENV_REFERENCE = re.compile(r"\$\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)\}")

# The host profile's top level stays closed; tool sections hold any key of
# that tool's own config.
HOST_KEYS = ("pull", "opencode", "claude", "codex")

# The substring that identifies a generated target. `--print-marker` prints it,
# a backup decision looks for it, and every composer writes it first. Claude
# Code records it as a `_generated` key because JSON allows no comment.
MARKER_PREFIXES = {
    "opencode": f"// generated by {SCRIPT_LABEL}",
    "claude": f'"{GENERATED_KEY}": "{SCRIPT_LABEL}',
    "codex": f"# generated by {SCRIPT_LABEL}",
}

# A diff line hides a value that looks like a credential, by key name or by the
# shape of the value itself: a provider's `headers.Authorization` is a secret
# even though no key in the path says "token", and a bare `sk-…` is a secret
# whatever it is called.
SECRET_KEY = re.compile(
    r"token|secret|api[-_]?key|apikey|auth(?:orization)?|bearer|credential|passw"
    r"|cookie|dsn|(?:^|_)key(?:_|$)|(?:^|_)pat(?:_|$)",
    re.IGNORECASE,
)
SECRET_VALUE = re.compile(r"^(?:sk-|Bearer |ghp_|xox)")
STRING_LITERAL = re.compile(
    r'"(?:[^"\\]|\\.)*"'
    r"|'[^']*'"
)
SECRET_ASSIGNMENTS = (
    re.compile(
        r'(?P<head>"(?P<key>[^"]+)"[ \t]*:[ \t]*)'
        r'"(?P<value>(?:[^"\\]|\\.)*)"'
    ),
    re.compile(
        r'(?P<head>(?P<key>[A-Za-z0-9_-]+|"[^"]+")[ \t]*=[ \t]*)'
        r'"(?P<value>(?:[^"\\]|\\.)*)"'
    ),
    re.compile(
        r"(?P<head>(?P<key>[A-Za-z0-9_-]+|\"[^\"]+\")[ \t]*=[ \t]*)"
        r"'(?P<value>[^']*)'"
    ),
)
SECRET_ARRAY_ASSIGNMENTS = (
    re.compile(r'(?P<head>"(?P<key>[^"]+)"[ \t]*:[ \t]*)(?P<value>\[.*)$'),
    re.compile(
        r'(?P<head>(?P<key>[A-Za-z0-9_-]+|"[^"]+")[ \t]*=[ \t]*)'
        r"(?P<value>\[.*)$"
    ),
)
MASKED_VALUE = '"***"'

# Verification against the real binary. opencode exits 0 on a config it silently
# repairs, so a rejection it logs against our own file counts as a failure too.
# `--print-logs` is what makes that log reach us at all; without it the command
# exits 0 and says nothing, whatever the config says.
VERIFY_TOOL = "opencode"
VERIFY_COMMAND = ("debug", "config", "--standalone", "--print-logs")
VERIFY_CONFIG_NAME = "opencode.jsonc"
VERIFY_CONFIG_ENV = "OPENCODE_CONFIG_DIR"
# The binary keeps its database, logs, and cache under the XDG directories of
# whoever invokes it; pointing them at the scratch tree keeps a render from
# touching a live opencode install.
VERIFY_XDG_DIRS = (
    ("XDG_CONFIG_HOME", "config"),
    ("XDG_DATA_HOME", "data"),
    ("XDG_CACHE_HOME", "cache"),
    ("XDG_STATE_HOME", "state"),
)
VERIFY_TIMEOUT = 30
VERIFY_OUTPUT_LINES = 20
VERIFY_DIAGNOSTIC = "configuration normalization diagnostic"
# `kind=unsupported` is a setting this opencode version no longer reads, which
# is not an error; `kind=invalid` is a value it cannot use.
VERIFY_REJECTION = "kind=invalid"

EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_ERROR = 2


PathPart = str | int


class ConfigError(Exception):
    """A source, host profile, or target cannot be composed or installed."""


class NonFiniteConstant(ValueError):
    """A JSON constant (`NaN`, `Infinity`) this script refuses."""

    def __init__(self, token: str) -> None:
        super().__init__(token)
        self.token = token


class _NonFiniteMarker:
    def __init__(self, token: str) -> None:
        self.token = token


@dataclass(frozen=True)
class Rendered:
    tool: str
    text: str
    target: Path


@dataclass(frozen=True)
class CodexEntry:
    """One scanned TOML key location: a table header or an assignment."""

    kind: str
    start: int
    end: int
    value_col: int = 0


@dataclass(frozen=True)
class CodexScan:
    """The locatable key map of the general Codex text."""

    entries: dict[tuple[str, ...], CodexEntry]
    unlocatable_owners: frozenset[tuple[str, ...]]
    dotted_namespaces: frozenset[tuple[str, ...]]
    insertion_lines: dict[tuple[str, ...], int]


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from None


def write_atomic(target: Path, text: str, mode: int) -> None:
    """Replace `target` with `text` in one rename; never write through a link."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=target.parent, prefix=TEMP_PREFIX)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as fh:
            try:
                fh.write(text)
            except UnicodeEncodeError:
                raise ConfigError(f"{target}: must be valid Unicode") from None
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def strip_comments(text: str) -> str:
    """Drop // and /* */ comments, leaving every string literal intact."""
    out: list[str] = []
    in_string = False
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if text.startswith("//", index):
            end = text.find("\n", index)
            index = length if end < 0 else end
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            if end < 0:
                raise ValueError("unterminated /* comment")
            out.append("\n" * text.count("\n", index, end))
            index = end + 2
            continue
        out.append(char)
        index += 1
    if in_string:
        raise ValueError("unterminated string")
    return "".join(out)


def strip_trailing_commas(text: str) -> str:
    """Drop a comma that is followed only by whitespace and a closing brace."""
    out: list[str] = []
    in_string = False
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == ",":
            look = index + 1
            while look < length and text[look] in " \t\r\n":
                look += 1
            if look < length and text[look] in "}]":
                index += 1
                continue
        out.append(char)
        index += 1
    return "".join(out)


def _reject_constant(token: str) -> Any:
    raise NonFiniteConstant(token)


def _marker_constant(token: str) -> Any:
    return _NonFiniteMarker(token)


def _find_nonfinite(
    value: Any, parts: tuple[PathPart, ...] = ()
) -> str | None:
    if isinstance(value, _NonFiniteMarker):
        return format_key_path(parts)
    if isinstance(value, dict):
        for key, entry in value.items():
            found = _find_nonfinite(entry, parts + (key,))
            if found is not None:
                return found
    elif isinstance(value, list):
        for index, entry in enumerate(value):
            found = _find_nonfinite(entry, parts + (index,))
            if found is not None:
                return found
    return None


def parse_jsonc(text: str) -> Any:
    """Parse JSONC: comments and trailing commas are not part of JSON."""
    cleaned = strip_trailing_commas(strip_comments(text))
    try:
        return json.loads(cleaned, parse_constant=_reject_constant)
    except NonFiniteConstant as exc:
        marked = json.loads(cleaned, parse_constant=_marker_constant)
        where = _find_nonfinite(marked) or "value"
        raise ValueError(f"{where}: {exc.token} is not allowed") from None


def load_jsonc(path: Path) -> Any:
    try:
        return parse_jsonc(read_text(path))
    except ValueError as exc:
        raise ConfigError(f"{path}: {exc}") from None


def deep_merge(base: Any, override: Any) -> Any:
    """Merge `override` into `base`: dicts recurse, all else replaces."""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return copy.deepcopy(override)
    merged = copy.deepcopy(base)
    for key, value in override.items():
        merged[key] = (
            deep_merge(merged[key], value) if key in merged else copy.deepcopy(value)
        )
    return merged


def check_merge_shapes(
    base: Any,
    override: Any,
    segments: tuple[str, ...],
    source: Path,
) -> None:
    """Reject an object/non-object clash, naming the key path and source."""
    if isinstance(base, dict) and isinstance(override, dict):
        for key, value in override.items():
            if key in base:
                check_merge_shapes(
                    base[key], value, segments + (key,), source
                )
        return
    if isinstance(base, dict) != isinstance(override, dict):
        raise ConfigError(
            f"{format_path(segments)}: host profile sets"
            f" {describe_value(override)} where {source.as_posix()} has"
            f" {describe_value(base)}"
        )


def merge_checked(
    base: Any,
    override: Any,
    segments: tuple[str, ...],
    source: Path,
) -> Any:
    check_merge_shapes(base, override, segments, source)
    return deep_merge(base, override)


def source_label(tool: str, host_label: str | None) -> str:
    source = SOURCE_FILES[tool].as_posix()
    if host_label is None:
        return f"{source} (no host profile)"
    return f"{source} + {host_label}"


def marker_line(tool: str, host_label: str | None) -> str:
    """The identifying first line of an opencode or codex target."""
    return f"{MARKER_PREFIXES[tool]} from {source_label(tool, host_label)} — do not edit"


def marker_value(host_label: str | None) -> str:
    """The `_generated` value that marks a claude target."""
    return f"{SCRIPT_LABEL} from {source_label('claude', host_label)} — do not edit"


def is_generated(tool: str, text: str) -> bool:
    """True when `text` was written by this script rather than by the user."""
    if tool == "claude":
        return MARKER_PREFIXES["claude"] in text
    return text.split("\n", 1)[0].startswith(MARKER_PREFIXES[tool])


def marker_text(tool: str, text: str) -> str:
    """The marker string a generated target carries, decoded."""
    if tool != "claude":
        return text.split("\n", 1)[0]
    try:
        document = json.loads(text)
    except ValueError:
        document = None
    if isinstance(document, dict):
        value = document.get(GENERATED_KEY)
        return value if isinstance(value, str) else ""
    # A damaged generated file still carries the marker text: fall back to the
    # line that holds it so the downgrade guard stays closed.
    for line in text.splitlines():
        if MARKER_PREFIXES["claude"] in line:
            return line
    return ""


def marker_label(tool: str, text: str) -> str | None:
    """The profile label a generated target's marker names, or None."""
    if not is_generated(tool, text):
        return None
    marker = marker_text(tool, text)
    start = marker.find(MARKER_FROM)
    end = marker.rfind(MARKER_END)
    if start < 0 or end <= start:
        return None
    label = marker[start + len(MARKER_FROM) : end]
    _, sep, profile = label.partition(" + ")
    return profile if sep and profile else None


def installed_profile(tool: str, text: str, repo: Path) -> Path | None:
    """The canonical host profile file a generated target was rendered from."""
    label = marker_label(tool, text)
    if label is None:
        return None
    path = Path(label)
    if not path.is_absolute():
        path = repo / path
    return canonical(path)


def refuse_downgrade(item: Rendered, current: str, repo: Path) -> None:
    """Reject a hostless render over a target that a host profile generated."""
    profile = installed_profile(item.tool, current, repo)
    if profile is None:
        return
    raise ConfigError(
        f"{item.tool}: {item.target} was rendered from {profile};"
        f" re-run with --host {profile} to keep it, or"
        f" with --host {GENERAL_ONLY} to downgrade deliberately"
    )


def format_segment(segment: str) -> str:
    return segment if BARE_KEY.fullmatch(segment) else json.dumps(segment)


def format_path(segments: tuple[str, ...]) -> str:
    return ".".join(format_segment(segment) for segment in segments)


def format_key_path(parts: tuple[PathPart, ...]) -> str:
    """Format key and list-index path parts, quoting key segments only."""
    text = ""
    keys: list[str] = []

    def flush() -> None:
        nonlocal text
        if not keys:
            return
        fragment = format_path(tuple(keys))
        text = f"{text}.{fragment}" if text else fragment
        keys.clear()

    for part in parts:
        if isinstance(part, int):
            flush()
            text += f"[{part}]"
        else:
            keys.append(part)
    flush()
    return text


def codex_path(segments: tuple[str, ...]) -> str:
    return format_path(("codex", *segments))


def expect_object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{path}: must be an object")
    return value


def check_unicode(value: str, path: str) -> None:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ConfigError(f"{path}: must be valid Unicode") from None


def expect_string(value: Any, path: str) -> None:
    if not isinstance(value, str):
        raise ConfigError(f"{path}: must be a string")
    check_unicode(value, path)


def describe_value(value: Any) -> str:
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, (int, float)):
        return "a number"
    return "null"


def reject_unknown(
    mapping: dict[str, Any], allowed: tuple[str, ...], path: str
) -> None:
    prefix = f"{path}." if path else ""
    for key in mapping:
        if key not in allowed:
            raise ConfigError(
                f"{prefix}{key}: unknown key (allowed: {', '.join(allowed)})"
            )


def check_pull(value: Any) -> None:
    if not isinstance(value, list):
        raise ConfigError("pull: must be a list of model names")
    for index, entry in enumerate(value):
        expect_string(entry, f"pull[{index}]")


def check_finite(value: float, path: str) -> None:
    if not math.isfinite(value):
        raise ConfigError(f"{path}: must be a finite number")


def check_codex_int(value: int, path: str) -> None:
    if not TOML_INT_MIN <= value <= TOML_INT_MAX:
        raise ConfigError(f"{path}: must be a signed 64-bit integer")


def validate_plain_value(
    value: Any, parts: tuple[PathPart, ...] = ()
) -> None:
    """Reject bad values anywhere in an opencode or claude section."""
    path = format_key_path(parts)
    if value is None:
        raise ConfigError(f"{path}: must not be null")
    if isinstance(value, bool) or isinstance(value, int):
        return
    if isinstance(value, str):
        check_unicode(value, path)
        return
    if isinstance(value, float):
        check_finite(value, path)
        return
    if isinstance(value, list):
        for index, entry in enumerate(value):
            validate_plain_value(entry, parts + (index,))
        return
    if isinstance(value, dict):
        for key, entry in value.items():
            validate_plain_value(entry, parts + (key,))
        return
    raise ConfigError(f"{path}: unsupported value")


def validate_codex_value(
    value: Any, segments: tuple[str, ...] = ()
) -> None:
    """Reject `null`, non-finite floats, object arrays, and nested arrays."""
    path = codex_path(segments)
    if value is None:
        raise ConfigError(f"{path}: must not be null")
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        check_codex_int(value, path)
        return
    if isinstance(value, str):
        check_unicode(value, path)
        return
    if isinstance(value, float):
        check_finite(value, path)
        return
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, (dict, list)) or entry is None:
                raise ConfigError(f"{path}: codex arrays must hold scalars only")
            if isinstance(entry, bool):
                continue
            if isinstance(entry, int):
                check_codex_int(entry, path)
                continue
            if isinstance(entry, str):
                check_unicode(entry, path)
                continue
            if isinstance(entry, float):
                check_finite(entry, path)
                continue
            raise ConfigError(f"{path}: codex arrays must hold scalars only")
        return
    if isinstance(value, dict):
        for key, entry in value.items():
            validate_codex_value(entry, segments + (key,))
        return
    raise ConfigError(f"{path}: unsupported value")


def check_claude(value: Any) -> None:
    section = expect_object(value, "claude")
    validate_plain_value(section, ("claude",))
    if "env" not in section:
        return
    env = expect_object(section["env"], "claude.env")
    for key, entry in env.items():
        expect_string(entry, format_path(("claude", "env", key)))


def check_codex(value: Any) -> None:
    section = expect_object(value, "codex")
    validate_codex_value(section, ("codex",))


def check_opencode(value: Any) -> None:
    section = expect_object(value, "opencode")
    validate_plain_value(section, ("opencode",))
    if "model" in section:
        expect_string(section["model"], "opencode.model")
    if "provider" in section:
        expect_object(section["provider"], "opencode.provider")
    if "policies" not in section:
        return
    policies = section["policies"]
    if not isinstance(policies, list):
        raise ConfigError("opencode.policies: must be a list of objects")
    for index, entry in enumerate(policies):
        expect_object(entry, f"opencode.policies[{index}]")


def validate_host(host: dict[str, Any]) -> None:
    """Reject a host profile whose shape would install a broken config."""
    reject_unknown(host, HOST_KEYS, "")
    if "pull" in host:
        check_pull(host["pull"])
    if "opencode" in host:
        check_opencode(host["opencode"])
    if "claude" in host:
        check_claude(host["claude"])
    if "codex" in host:
        check_codex(host["codex"])


def expand_string(text: str, path: str, profile: Path) -> str:
    """Replace each `${NAME}` in one host profile string from the environment."""

    def substitute(match: re.Match[str]) -> str:
        name = match.group("name")
        value = os.environ.get(name)
        if not value:
            raise ConfigError(
                f"host: {profile}: {path}: ${{{name}}} is not set in the"
                " environment"
            )
        return value

    return ENV_REFERENCE.sub(substitute, text)


def expand_value(
    value: Any, parts: tuple[PathPart, ...], profile: Path
) -> Any:
    """Expand environment references in a host profile value of any shape."""
    if isinstance(value, str):
        return expand_string(value, format_key_path(parts), profile)
    if isinstance(value, list):
        return [
            expand_value(entry, parts + (index,), profile)
            for index, entry in enumerate(value)
        ]
    if isinstance(value, dict):
        return expand_object(value, parts, profile)
    return value


def expand_object(
    mapping: dict[str, Any], parts: tuple[PathPart, ...], profile: Path
) -> dict[str, Any]:
    return {
        key: expand_value(entry, parts + (key,), profile)
        for key, entry in mapping.items()
    }


def host_section(name: str, host: dict[str, Any] | None) -> dict[str, Any]:
    if host is None:
        return {}
    section = host.get(name)
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise ConfigError(f"host: section `{name}` must be an object")
    return section


def compose_opencode(
    general: dict[str, Any], section: dict[str, Any], host_label: str | None
) -> str:
    merged = merge_checked(
        general, section, ("opencode",), SOURCE_FILES["opencode"]
    )
    header = marker_line("opencode", host_label)
    return f"{header}\n{json.dumps(merged, indent=2, ensure_ascii=False)}\n"


def compose_claude(
    general: dict[str, Any], section: dict[str, Any], host_label: str | None
) -> str:
    merged = merge_checked(general, section, ("claude",), SOURCE_FILES["claude"])
    merged[GENERATED_KEY] = marker_value(host_label)
    return json.dumps(merged, indent=2, ensure_ascii=False) + "\n"


def toml_quote(text: str) -> str:
    """Quote for TOML; JSON escapes are a valid subset of TOML's."""
    return json.dumps(text, ensure_ascii=False)


def toml_key(key: str) -> str:
    return key if BARE_KEY.fullmatch(key) else toml_quote(key)


def toml_table_header(path: tuple[str, ...]) -> str:
    return "[" + ".".join(toml_key(segment) for segment in path) + "]"


def toml_value(value: Any, path: tuple[str, ...]) -> str:
    where = codex_path(path)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if not TOML_INT_MIN <= value <= TOML_INT_MAX:
            raise ConfigError(f"{where}: must be a signed 64-bit integer")
        return json.dumps(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ConfigError(f"{where}: must be a finite number")
        return json.dumps(value)
    if isinstance(value, str):
        return toml_quote(value)
    if isinstance(value, list):
        entries: list[str] = []
        for entry in value:
            if isinstance(entry, (dict, list)) or entry is None:
                raise ConfigError(f"{where}: array must hold scalars only")
            entries.append(toml_value(entry, path))
        return "[" + ", ".join(entries) + "]"
    if value is None:
        raise ConfigError(f"{where}: must not be null")
    raise ConfigError(f"{where}: has an unsupported TOML value: {value!r}")


def toml_assignment(
    key: str, value: Any, path: tuple[str, ...] | None = None
) -> str:
    segments = (key,) if path is None else path
    return f"{toml_key(key)} = {toml_value(value, segments)}"


def parse_toml_key(text: str) -> tuple[str, ...]:
    """Split a TOML dotted key into its decoded segments."""
    parts: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index] in " \t":
            index += 1
        if index >= length:
            break
        if text[index] in "\"'":
            quote = text[index]
            start = index
            index += 1
            if quote == '"':
                while index < length:
                    if text[index] == "\\":
                        index += 2
                        continue
                    if text[index] == '"':
                        index += 1
                        break
                    index += 1
            else:
                while index < length and text[index] != "'":
                    index += 1
                if index < length:
                    index += 1
            fragment = text[start:index]
            try:
                part = tomllib.loads(f"k = {fragment}")["k"]
            except tomllib.TOMLDecodeError:
                raise ValueError(f"bad TOML key {text!r}") from None
            if not isinstance(part, str):
                raise ValueError(f"bad TOML key {text!r}")
            parts.append(part)
        else:
            match = BARE_KEY.match(text, index)
            if match is None:
                raise ValueError(f"bad TOML key {text!r}")
            parts.append(match.group(0))
            index = match.end()
        while index < length and text[index] in " \t":
            index += 1
        if index < length and text[index] == ".":
            index += 1
            continue
        if index < length:
            raise ValueError(f"bad TOML key {text!r}")
    return tuple(parts)


def parse_table_header(line: str) -> tuple[bool, tuple[str, ...]] | None:
    """Parse `[a.b]` or `[[a]]`; return (is_array, key path)."""
    stripped = line.strip()
    if not stripped.startswith("["):
        return None
    array = stripped.startswith("[[")
    index = 2 if array else 1
    start = index
    quote: str | None = None
    while index < len(stripped):
        char = stripped[index]
        if quote is not None:
            if quote == '"' and char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in "\"'":
            quote = char
            index += 1
            continue
        if char == "]":
            if array:
                if index + 1 < len(stripped) and stripped[index + 1] == "]":
                    return True, parse_toml_key(stripped[start:index].strip())
                index += 1
                continue
            return False, parse_toml_key(stripped[start:index].strip())
        index += 1
    return None


def split_assignment(line: str) -> int | None:
    """The index of the assignment's `=` outside quotes, or None."""
    quote: str | None = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote is not None:
            if quote == '"' and char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in "\"'":
            quote = char
            index += 1
            continue
        if char == "#":
            return None
        if char == "=":
            return index
        index += 1
    return None


def scan_value_span(lines: list[str], start: int, column: int) -> int:
    """The exclusive end line of a TOML value beginning at `start:column`."""
    depth = 0
    triple: str | None = None
    for index in range(start, len(lines)):
        line = lines[index]
        position = column if index == start else 0
        length = len(line)
        while position < length:
            if triple is not None:
                if triple == '"""':
                    if line[position] == "\\":
                        position += 2
                        continue
                    if line.startswith('"""', position):
                        triple = None
                        position += 3
                        continue
                    position += 1
                    continue
                if line.startswith("'''", position):
                    triple = None
                    position += 3
                    continue
                position += 1
                continue
            char = line[position]
            if char == "#":
                break
            if line.startswith('"""', position):
                triple = '"""'
                position += 3
                continue
            if line.startswith("'''", position):
                triple = "'''"
                position += 3
                continue
            if char == '"':
                position += 1
                while position < length:
                    if line[position] == "\\":
                        position += 2
                        continue
                    if line[position] == '"':
                        position += 1
                        break
                    position += 1
                continue
            if char == "'":
                closing = line.find("'", position + 1)
                position = length if closing < 0 else closing + 1
                continue
            if char in "[{":
                depth += 1
            elif char in "]}":
                if depth > 0:
                    depth -= 1
            position += 1
        if depth <= 0 and triple is None:
            return index + 1
    return len(lines)


def inline_comment_suffix(line: str, value_col: int) -> str:
    """The trailing inline comment text after a single-line TOML value."""
    depth = 0
    position = value_col
    length = len(line)
    while position < length:
        char = line[position]
        if char == '"':
            if line.startswith('"""', position):
                closing = line.find('"""', position + 3)
                position = length if closing < 0 else closing + 3
                continue
            position += 1
            while position < length:
                if line[position] == "\\":
                    position += 2
                    continue
                if line[position] == '"':
                    position += 1
                    break
                position += 1
            continue
        if char == "'":
            if line.startswith("'''", position):
                closing = line.find("'''", position + 3)
                position = length if closing < 0 else closing + 3
                continue
            closing = line.find("'", position + 1)
            position = length if closing < 0 else closing + 1
            continue
        if char in "[{":
            depth += 1
        elif char in "]}":
            if depth > 0:
                depth -= 1
        elif char == "#" and depth == 0:
            value_end = position
            while value_end > value_col and line[value_end - 1] in " \t":
                value_end -= 1
            return line[value_end:]
        position += 1
    return ""


def scan_codex(lines: list[str]) -> CodexScan:
    """Locate every assignment and table header in the general Codex text."""
    entries: dict[tuple[str, ...], CodexEntry] = {}
    unlocatable: set[tuple[str, ...]] = set()
    header_paths: set[tuple[str, ...]] = set()
    dotted_candidates: set[tuple[str, ...]] = set()
    header_records: list[tuple[int, tuple[str, ...]]] = []
    all_header_starts: list[int] = []
    assignments: list[CodexEntry] = []
    current_table: tuple[str, ...] = ()
    current_unlocatable = False
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue
        if stripped.startswith("["):
            header = parse_table_header(line)
            if header is not None:
                array, path = header
                all_header_starts.append(index)
                header_paths.add(path)
                if array:
                    entries[path] = CodexEntry("unlocatable", index, index + 1)
                    unlocatable.add(path)
                else:
                    entries[path] = CodexEntry("header", index, index + 1)
                    header_records.append((index, path))
                current_table = path
                current_unlocatable = array
                index += 1
                continue
        equals = split_assignment(line)
        if equals is None:
            index += 1
            continue
        try:
            key_parts = parse_toml_key(line[:equals].strip())
        except ValueError:
            index += 1
            continue
        value_col = equals + 1
        while value_col < len(line) and line[value_col] in " \t":
            value_col += 1
        end = scan_value_span(lines, index, value_col)
        path = current_table + key_parts
        if current_unlocatable:
            entries[path] = CodexEntry("unlocatable", index, end)
        else:
            if len(key_parts) > 1:
                for depth in range(1, len(key_parts)):
                    dotted_candidates.add(current_table + key_parts[:depth])
            inline = value_col < len(line) and line[value_col] == "{"
            entry = CodexEntry("assignment", index, end, value_col)
            entries[path] = entry
            assignments.append(entry)
            if inline:
                unlocatable.add(path)
        index = end
    header_starts_sorted = sorted(all_header_starts)
    insertion_lines: dict[tuple[str, ...], int] = {}
    for start, path in header_records:
        next_starts = [line for line in header_starts_sorted if line > start]
        body_end = min(next_starts) if next_starts else len(lines)
        last_end: int | None = None
        for entry in assignments:
            if start < entry.start < body_end:
                last_end = (
                    entry.end if last_end is None else max(last_end, entry.end)
                )
        insertion_lines[path] = last_end if last_end is not None else start + 1
    dotted_namespaces = frozenset(
        path for path in dotted_candidates if path not in header_paths
    )
    return CodexScan(
        entries,
        frozenset(unlocatable),
        dotted_namespaces,
        insertion_lines,
    )


def check_marker_placement(lines: list[str], index: int, has_tables: bool) -> None:
    """Reject a marker position that would move the injected keys."""

    def significant(text: str) -> bool:
        return bool(text) and not text.startswith("#")

    for line in lines[:index]:
        if line.lstrip().startswith("["):
            raise ConfigError(
                f"`{CODEX_MARKER}` sits after a table header; move it above the"
                " first one, where the top-level keys live"
            )
    if not has_tables:
        return
    for line in lines[index + 1 :]:
        stripped = line.strip()
        if not significant(stripped):
            continue
        if not stripped.startswith("["):
            raise ConfigError(
                f"the injected table would swallow `{stripped}`;"
                f" move `{CODEX_MARKER}` above the first table header"
            )
        return


def collapse_blank_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if line == "" and out and out[-1] == "":
            continue
        out.append(line)
    return out


def values_equal(first: Any, second: Any) -> bool:
    """Type-aware document equality: `true` is not `1`, `1` is not `1.0`."""
    if type(first) is not type(second):
        return False
    if isinstance(first, dict):
        if first.keys() != second.keys():
            return False
        return all(values_equal(first[key], second[key]) for key in first)
    if isinstance(first, list):
        return len(first) == len(second) and all(
            values_equal(one, two) for one, two in zip(first, second)
        )
    return bool(first == second)


def first_difference(
    expected: Any, actual: Any, segments: tuple[str, ...] = ()
) -> tuple[str, ...] | None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in expected:
            if key not in actual:
                return segments + (key,)
            difference = first_difference(
                expected[key], actual[key], segments + (key,)
            )
            if difference is not None:
                return difference
        for key in actual:
            if key not in expected:
                return segments + (key,)
        return None
    if values_equal(expected, actual):
        return None
    return segments


def emit_new_table(
    path: tuple[str, ...], value: dict[str, Any], out: list[str]
) -> None:
    """Append one new table subtree: scalars first, then child tables."""
    scalars = [
        (key, entry)
        for key, entry in value.items()
        if not isinstance(entry, dict)
    ]
    children = [
        (key, entry) for key, entry in value.items() if isinstance(entry, dict)
    ]
    if scalars or not children:
        out.append(toml_table_header(path))
        for key, entry in scalars:
            out.append(toml_assignment(key, entry, path + (key,)))
    for key, entry in children:
        if out and out[-1] != "":
            out.append("")
        emit_new_table(path + (key,), entry, out)


def compose_codex(
    text: str,
    host: dict[str, Any] | None,
    host_label: str | None,
    custom_text: str = "",
) -> str:
    lines = text.split("\n")
    markers = [
        index for index, line in enumerate(lines) if line.strip() == CODEX_MARKER
    ]
    if len(markers) != 1:
        raise ConfigError(
            f"general source needs exactly one `{CODEX_MARKER}` line,"
            f" found {len(markers)}"
        )
    source = SOURCE_FILES["codex"]
    try:
        general_doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"the general source does not parse ({exc})") from None
    section = host_section("codex", host)
    patch_section = copy.deepcopy(section)
    general_developer = general_doc.get(CODEX_DEVELOPER_KEY, "")
    if CODEX_DEVELOPER_KEY in general_doc and not isinstance(
        general_developer, str
    ):
        raise ConfigError(
            f"{codex_path((CODEX_DEVELOPER_KEY,))}: must be a string"
        )
    if custom_text:
        base = patch_section.get(CODEX_DEVELOPER_KEY, general_developer)
        if base is None:
            base = ""
        if not isinstance(base, str):
            raise ConfigError(
                f"{codex_path((CODEX_DEVELOPER_KEY,))}: must be a string"
            )
        combined = f"{base}\n\n{custom_text}" if base else custom_text
        patch_section[CODEX_DEVELOPER_KEY] = combined.rstrip()
    expected_doc = merge_checked(
        general_doc, patch_section, ("codex",), source
    )
    scan = scan_codex(lines)
    missing = object()
    replacements: dict[int, tuple[int, str]] = {}
    insertions: dict[tuple[str, ...], list[tuple[str, Any]]] = {}
    top_scalars: list[tuple[str, Any]] = []
    new_tables: dict[tuple[str, ...], dict[str, Any]] = {}
    marker_blocks: list[tuple[str, tuple[str, ...]]] = []
    implicit_scalars: dict[tuple[str, ...], list[tuple[str, Any]]] = {}

    def keep_error(path: tuple[str, ...]) -> ConfigError:
        return ConfigError(f"{codex_path(path)}: {CODEX_KEEP_HINT}")

    def record_replacement(path: tuple[str, ...], value: Any) -> None:
        entry = scan.entries.get(path)
        if entry is None or entry.kind != "assignment":
            raise keep_error(path)
        if path == (CODEX_DEVELOPER_KEY,) and custom_text:
            expected_line = toml_assignment(
                CODEX_DEVELOPER_KEY,
                general_doc.get(CODEX_DEVELOPER_KEY, ""),
            )
            line = lines[entry.start]
            trailing = line[len(expected_line) :] if line.startswith(
                expected_line
            ) else None
            if trailing is None or (
                trailing.strip() and not trailing.lstrip().startswith("#")
            ):
                raise ConfigError(
                    f"{codex_path((CODEX_DEVELOPER_KEY,))}: keep"
                    f" `{CODEX_DEVELOPER_KEY}` on one basic-string line in the"
                    " general source; the custom overlay rewrites that"
                    " assignment"
                )
        prefix = lines[entry.start][: entry.value_col]
        suffix = (
            inline_comment_suffix(lines[entry.start], entry.value_col)
            if entry.end == entry.start + 1
            else ""
        )
        replacements[entry.start] = (
            entry.end,
            prefix + toml_value(value, path) + suffix,
        )

    def process(path: tuple[str, ...], value: Any, general_value: Any) -> None:
        if general_value is not missing and values_equal(general_value, value):
            return
        if any(
            path[:depth] in scan.unlocatable_owners
            for depth in range(1, len(path))
        ):
            raise keep_error(path)
        if general_value is not missing:
            if isinstance(general_value, dict) and isinstance(value, dict):
                for key, entry in value.items():
                    child = (
                        general_value[key]
                        if key in general_value
                        else missing
                    )
                    process(path + (key,), entry, child)
                return
            record_replacement(path, value)
            return
        parent = path[:-1]
        if parent and parent in scan.dotted_namespaces:
            raise keep_error(path)
        if isinstance(value, dict):
            new_tables[path] = value
            marker_blocks.append(("table", path))
            return
        if not parent:
            top_scalars.append((path[-1], value))
            return
        header = scan.entries.get(parent)
        if header is not None and header.kind == "header":
            insertions.setdefault(parent, []).append((path[-1], value))
            return
        if parent not in implicit_scalars:
            implicit_scalars[parent] = []
            marker_blocks.append(("implicit", parent))
        implicit_scalars[parent].append((path[-1], value))

    for key, value in patch_section.items():
        general_value = (
            general_doc[key] if key in general_doc else missing
        )
        process((key,), value, general_value)

    emitted: list[str] = []
    for key, value in top_scalars:
        emitted.append(toml_assignment(key, value, (key,)))
    for kind, path in marker_blocks:
        if emitted and emitted[-1] != "":
            emitted.append("")
        if kind == "table":
            emit_new_table(path, new_tables[path], emitted)
        else:
            emitted.append(toml_table_header(path))
            for key, value in implicit_scalars[path]:
                emitted.append(toml_assignment(key, value, path + (key,)))
    if not section:
        emitted_lines = [*emitted, CODEX_NO_HOST_NOTE]
    else:
        emitted_lines = emitted
    has_tables = any(line.startswith("[") for line in emitted_lines)
    check_marker_placement(lines, markers[0], has_tables)

    inserts_at: dict[int, list[str]] = {}
    for parent, pairs in insertions.items():
        line_index = scan.insertion_lines[parent]
        target = inserts_at.setdefault(line_index, [])
        for key, value in pairs:
            target.append(toml_assignment(key, value, parent + (key,)))
    marker_index = markers[0]
    out_lines: list[str] = []
    index = 0
    while index < len(lines):
        if index in inserts_at:
            out_lines.extend(inserts_at[index])
        if index == marker_index:
            out_lines.extend(emitted_lines)
            index += 1
            continue
        if index in replacements:
            end, new_line = replacements[index]
            out_lines.append(new_line)
            index = end
            continue
        out_lines.append(lines[index])
        index += 1
    if len(lines) in inserts_at:
        out_lines.extend(inserts_at[len(lines)])
    body = "\n".join(collapse_blank_lines(out_lines))
    composed = f"{marker_line('codex', host_label)}\n{body}"
    try:
        actual_doc = tomllib.loads(body)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(
            f"{codex_path(())}: the composed config does not parse ({exc})"
        ) from None
    if not values_equal(expected_doc, actual_doc):
        difference = first_difference(expected_doc, actual_doc) or ()
        raise ConfigError(
            f"{codex_path(difference)}: the composed config does not match the"
            " merged document"
        )
    return composed


def validate(tool: str, source: Path, text: str) -> None:
    try:
        if tool == "codex":
            tomllib.loads(text)
        elif tool == "opencode":
            parse_jsonc(text)
        else:
            json.loads(text)
    except ValueError as exc:
        raise ConfigError(
            f"{source}: the composed config does not parse; any position in the"
            f" message is in the composed file, not in this source ({exc})"
        ) from None


def render(
    tool: str,
    repo: Path,
    host_label: str | None,
    host: dict[str, Any] | None,
    custom_text: str = "",
) -> Rendered:
    source = repo / SOURCE_FILES[tool]
    try:
        section = host_section(tool, host)
        if tool == "codex":
            text = compose_codex(read_text(source), host, host_label, custom_text)
        else:
            general = load_jsonc(source)
            if not isinstance(general, dict):
                raise ConfigError(f"{source}: top level must be a JSON object")
            compose = compose_opencode if tool == "opencode" else compose_claude
            text = compose(general, section, host_label)
        validate(tool, source, text)
    except ConfigError as exc:
        raise ConfigError(f"{tool}: {exc}") from None
    return Rendered(tool, text, Path(TARGET_FILES[tool]).expanduser())


def render_all(
    tools: list[str],
    repo: Path,
    host_label: str | None,
    host: dict[str, Any] | None,
    custom_text: str = "",
) -> list[Rendered]:
    """Compose and validate every target before the first one is touched."""
    return [render(tool, repo, host_label, host, custom_text) for tool in tools]


def canonical(path: Path) -> Path:
    """The canonical absolute path, symlinks resolved where they exist."""
    try:
        return path.resolve()
    except OSError:
        return Path(os.path.abspath(str(path)))


def resolve_custom_dir(repo: Path, explicit: str | None) -> Path:
    """The custom overlay folder: --custom-dir, then the environment, then
    the sibling of the repository. Canonical, matching setup.sh: symlinks and
    `..` are resolved when the folder exists."""
    if explicit:
        raw = explicit
    elif os.environ.get(CUSTOM_DIR_ENV):
        raw = os.environ[CUSTOM_DIR_ENV]
    else:
        raw = str(repo.parent / CUSTOM_DIR_NAME)
    return canonical(Path(os.path.expanduser(raw)))


def profile_label(repo: Path, path: Path) -> str:
    """The marker label of a canonical profile file: `hosts/<file>` when it is
    directly under the canonical repo hosts/ directory, else its absolute path."""
    if path.parent == canonical(repo / HOSTS_DIR):
        return f"{HOSTS_DIR}/{path.name}"
    return str(path)


def resolve_host_path(
    repo: Path, spec: str | None, custom_dir: Path
) -> Path | None:
    """The canonical profile file a host spec selects, or None for no host.

    An absolute path reads that file; a bare name reads
    `<repo>/hosts/<name>.jsonc` first, then `<overlay>/hosts/<name>.jsonc`.
    """
    if not spec:
        return None
    if HOST_SPEC_SEP in spec:
        if not spec.startswith(HOST_SPEC_ABSOLUTE):
            raise ConfigError(
                f"host spec must be a bare name or an absolute path: {spec}"
            )
        path = Path(spec)
        if not path.is_file():
            raise ConfigError(f"host: {spec}: no such host profile")
        return canonical(path)
    candidates = (
        repo / HOSTS_DIR / f"{spec}{HOST_SUFFIX}",
        custom_dir / HOSTS_DIR / f"{spec}{HOST_SUFFIX}",
    )
    for candidate in candidates:
        if candidate.is_file():
            return canonical(candidate)
    joined = " or ".join(str(candidate) for candidate in candidates)
    raise ConfigError(f"host: {joined}: no such host profile")


def custom_prompt(custom_dir: Path) -> str:
    """The overlay prompt text, trimmed; empty when the folder has none."""
    path = custom_dir / CUSTOM_PROMPT_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path}: not valid UTF-8 ({exc.reason})") from None
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from None
    return text.strip()


def load_host(path: Path | None) -> dict[str, Any] | None:
    """Load, validate, and expand the profile at `path`; None for no host."""
    if path is None:
        return None
    if not path.is_file():
        raise ConfigError(f"host: {path}: no such host profile")
    try:
        profile = load_jsonc(path)
    except ConfigError as exc:
        raise ConfigError(f"host: {exc}") from None
    if not isinstance(profile, dict):
        raise ConfigError(f"host: {path}: profile must be a JSON object")
    validate_host(profile)
    return expand_object(profile, (), path)


def read_target(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror}") from None


def select_tools(names: list[str]) -> list[str]:
    if not names:
        return list(TOOLS)
    unknown = [name for name in names if name not in TOOLS]
    if unknown:
        raise ConfigError(
            f"{unknown[0]}: unknown tool (choose from {', '.join(TOOLS)})"
        )
    return names


@dataclass
class MaskState:
    """Open secret-named array value carried across diff lines."""

    array_depth: int = 0


def mask_always(match: re.Match[str]) -> str:
    return MASKED_VALUE


def array_depth_after(line: str, depth: int, start: int = 0) -> int:
    """Update bracket depth across one line, ignoring strings and comments."""
    position = start
    length = len(line)
    while position < length:
        char = line[position]
        if char in "\"'":
            quote = char
            position += 1
            while position < length:
                if quote == '"' and line[position] == "\\":
                    position += 2
                    continue
                if line[position] == quote:
                    position += 1
                    break
                position += 1
            continue
        if char == "#":
            break
        if char == "[":
            depth += 1
        elif char == "]" and depth > 0:
            depth -= 1
        position += 1
    return depth


def mask_secret_array(line: str, state: MaskState | None) -> str | None:
    for pattern in SECRET_ARRAY_ASSIGNMENTS:
        match = pattern.search(line)
        if match is None or SECRET_KEY.search(match.group("key")) is None:
            continue
        value_start = match.start("value")
        masked = STRING_LITERAL.sub(mask_always, line[value_start:])
        if state is not None:
            state.array_depth = array_depth_after(line, 0, value_start)
        return line[:value_start] + masked
    return None


def mask_line(line: str, state: MaskState | None = None) -> str:
    """Hide credential values in one diff line, in any string literal."""
    if state is not None and state.array_depth > 0:
        masked = STRING_LITERAL.sub(mask_always, line)
        state.array_depth = array_depth_after(line, state.array_depth)
        return masked
    array_masked = mask_secret_array(line, state)
    if array_masked is not None:
        line = array_masked
    else:
        for pattern in SECRET_ASSIGNMENTS:
            line = pattern.sub(mask_assignment, line)
    return STRING_LITERAL.sub(mask_literal, line)


def mask_assignment(match: re.Match[str]) -> str:
    key_is_secret = SECRET_KEY.search(match.group("key"))
    value_is_secret = SECRET_VALUE.match(match.group("value"))
    if key_is_secret or value_is_secret:
        return f'{match.group("head")}{MASKED_VALUE}'
    return match.group(0)


def mask_literal(match: re.Match[str]) -> str:
    literal = match.group(0)
    return MASKED_VALUE if SECRET_VALUE.match(literal[1:-1]) else literal


def print_diff(current: str, item: Rendered) -> None:
    state = MaskState()
    for line in difflib.unified_diff(
        current.splitlines(),
        item.text.splitlines(),
        fromfile=f"installed {item.target}",
        tofile=f"composed {item.tool}",
        lineterm="",
    ):
        if line.startswith(("--- ", "+++ ", "@@")):
            state.array_depth = 0
        print(mask_line(line, state))


def scope_label(tools: list[str]) -> str:
    """Name the tools a summary covers: setup.sh renders one tool per process."""
    return f"({', '.join(tools)})"


def rerun_hint(
    host_path: Path | None, rendered: list[Rendered], repo: Path
) -> str:
    """A command that updates the targets without dropping the installed host.

    The hint always names the canonical absolute profile path, whichever spec
    selected it, so a later overlay or repo change cannot select another file.
    """
    command = f"bash {SETUP_LABEL} render"
    host = host_path
    if host is None:
        for item in rendered:
            host = installed_profile(item.tool, read_target(item.target), repo)
            if host is not None:
                break
    return command if host is None else f"{command} --host {host}"


def scan(rendered: list[Rendered]) -> int:
    """Print ok or drift with a masked diff per target; return the drift count."""
    drifted = 0
    for item in rendered:
        current = read_target(item.target)
        if current == item.text:
            print(f"ok       {item.tool:<9} {item.target}")
            continue
        drifted += 1
        print(f"drift    {item.tool:<9} {item.target}")
        print_diff(current, item)
    return drifted


def verify_tail(output: str) -> str:
    lines = output.splitlines()[:VERIFY_OUTPUT_LINES]
    if not lines:
        return "  (no output)"
    return "\n".join(f"  {line}" for line in lines)


def verify_problems(
    returncode: int, stdout: str, stderr: str, config_path: Path
) -> str:
    """Say how the binary rejected the composed config, or "" when it loaded it."""
    command = " ".join((VERIFY_TOOL, *VERIFY_COMMAND))
    if returncode != 0:
        return f"`{command}` exited {returncode}\n{verify_tail(f'{stdout}{stderr}')}"
    names = {str(config_path), os.path.realpath(config_path)}
    if not any(name in stdout for name in names):
        return f"`{command}` did not load {config_path}\n{verify_tail(stdout)}"
    diagnostics = [
        line
        for line in stderr.splitlines()
        if VERIFY_DIAGNOSTIC in line
        and VERIFY_REJECTION in line
        and str(config_path) in line
    ]
    if not diagnostics:
        return ""
    tail = verify_tail("\n".join(diagnostics))
    return f"`{command}` rejected part of the composed config\n{tail}"


def verify_environment(config_dir: Path) -> dict[str, str]:
    """An environment in which the binary writes only under `config_dir`."""
    environment = {**os.environ, VERIFY_CONFIG_ENV: str(config_dir)}
    for name, subdir in VERIFY_XDG_DIRS:
        directory = config_dir / subdir
        directory.mkdir(parents=True, exist_ok=True)
        environment[name] = str(directory)
    return environment


def kill_group(process: subprocess.Popen[str]) -> None:
    """Kill the process and whatever it spawned, then reap it."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        process.kill()
    process.communicate()


def run_verify(command: list[str], config_dir: Path) -> tuple[int, str, str]:
    """Run the binary inside `config_dir`; on a timeout, take the group with it."""
    try:
        environment = verify_environment(config_dir)
        process = subprocess.Popen(
            command,
            cwd=config_dir,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as exc:
        raise ConfigError(
            f"{VERIFY_TOOL}: cannot run `{' '.join(command)}`: {exc}"
        ) from None
    try:
        stdout, stderr = process.communicate(timeout=VERIFY_TIMEOUT)
    except subprocess.TimeoutExpired:
        kill_group(process)
        raise ConfigError(
            f"{VERIFY_TOOL}: `{' '.join(command)}` did not finish within"
            f" {VERIFY_TIMEOUT}s"
        ) from None
    return process.returncode, stdout, stderr


def verify_opencode(item: Rendered) -> bool:
    """Load the composed config with the real binary; return False if skipped."""
    binary = shutil.which(VERIFY_TOOL)
    if binary is None:
        print(
            f"render-configs: {VERIFY_TOOL} is not on PATH;"
            " the composed config was not verified",
            file=sys.stderr,
        )
        return False
    config_dir = Path(tempfile.mkdtemp(prefix=TEMP_PREFIX))
    try:
        config_path = config_dir / VERIFY_CONFIG_NAME
        try:
            config_path.write_text(item.text, encoding="utf-8")
        except OSError as exc:
            raise ConfigError(f"{VERIFY_TOOL}: {config_path}: {exc.strerror}") from None
        command = [binary, *VERIFY_COMMAND]
        returncode, stdout, stderr = run_verify(command, config_dir)
        problems = verify_problems(returncode, stdout, stderr, config_path)
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
    if problems:
        raise ConfigError(f"{VERIFY_TOOL}: {problems}")
    return True


def backup_path(target: Path) -> Path:
    """The first free <target>.bak, <target>.bak.1, ... — never overwrite one."""
    candidate = Path(f"{target}{BACKUP_SUFFIX}")
    number = 0
    while candidate.exists() or candidate.is_symlink():
        number += 1
        candidate = Path(f"{target}{BACKUP_SUFFIX}.{number}")
    return candidate


def back_up_foreign(item: Rendered) -> Path | None:
    """Move a foreign regular file aside just before it is replaced.

    A symlink is left to `os.replace`: its target stays untouched. A file this
    script generated gets no backup, so a second install keeps the first one.
    An earlier backup is never reused: the next one is numbered.
    """
    target = item.target
    if target.is_symlink() or not target.is_file():
        return None
    try:
        current = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = ""
    if is_generated(item.tool, current):
        return None
    backup = backup_path(target)
    try:
        os.replace(target, backup)
    except OSError as exc:
        raise ConfigError(f"{item.tool}: {target}: {exc.strerror}") from None
    return backup


def cmd_pull(host: dict[str, Any] | None) -> int:
    for entry in (host or {}).get("pull") or []:
        print(entry)
    return EXIT_OK


def cmd_check(
    repo: Path,
    host_path: Path | None,
    host: dict[str, Any] | None,
    tools: list[str],
    custom_text: str = "",
) -> int:
    host_label = None if host_path is None else profile_label(repo, host_path)
    rendered = render_all(tools, repo, host_label, host, custom_text)
    drifted = scan(rendered)
    scope = scope_label(tools)
    if drifted:
        hint = rerun_hint(host_path, rendered, repo)
        print(f"\n{drifted} target(s) drifted {scope}. Run {hint} to update.")
        return EXIT_DRIFT
    print(f"\nAll targets up to date {scope}.")
    return EXIT_OK


def cmd_dry_run(
    repo: Path,
    host_path: Path | None,
    host: dict[str, Any] | None,
    tools: list[str],
    custom_text: str = "",
) -> int:
    host_label = None if host_path is None else profile_label(repo, host_path)
    rendered = render_all(tools, repo, host_label, host, custom_text)
    drifted = scan(rendered)
    scope = scope_label(tools)
    if not drifted:
        print(f"\nAll targets up to date {scope} — dry run, nothing written.")
        return EXIT_OK
    print(f"\n{drifted} target(s) would change {scope} — dry run, nothing written.")
    print(f"Run {rerun_hint(host_path, rendered, repo)} to update.")
    return EXIT_OK


def cmd_verify(rendered: list[Rendered]) -> int:
    for item in rendered:
        if item.tool != VERIFY_TOOL:
            continue
        state = "verified" if verify_opencode(item) else "unverified"
        print(f"{state:<10} {item.tool:<9} {item.target} (nothing written)")
        return EXIT_OK
    raise ConfigError(f"--verify needs the {VERIFY_TOOL} target; name it in TOOL")


def cmd_install(
    rendered: list[Rendered],
    backup_foreign: bool,
    verify: bool,
    guard_downgrade: bool,
    repo: Path,
) -> int:
    # A hostless render must not silently replace what a host profile generated.
    if guard_downgrade:
        for item in rendered:
            refuse_downgrade(item, read_target(item.target), repo)
    # Verification, then backup, then replace: nothing outside this order.
    if verify:
        for item in rendered:
            if item.tool == VERIFY_TOOL:
                verify_opencode(item)
    for item in rendered:
        if read_target(item.target) == item.text and not item.target.is_symlink():
            mode = TARGET_MODES[item.tool]
            try:
                if (item.target.stat().st_mode & MODE_MASK) != mode:
                    os.chmod(item.target, mode)
            except OSError as exc:
                raise ConfigError(
                    f"{item.tool}: {item.target}: {exc.strerror}"
                ) from None
            print(f"ok       {item.tool:<9} {item.target}")
            continue
        if backup_foreign:
            backup = back_up_foreign(item)
            if backup is not None:
                print(f"backup   {item.tool:<9} {item.target} -> {backup}")
        try:
            write_atomic(item.target, item.text, TARGET_MODES[item.tool])
        except OSError as exc:
            raise ConfigError(f"{item.tool}: {item.target}: {exc.strerror}") from None
        print(f"wrote    {item.tool:<9} {item.target}")
    scope = scope_label([item.tool for item in rendered])
    print(f"\n{len(rendered)} target(s) checked {scope}.")
    return EXIT_OK


def cmd_print_target(tool: str) -> int:
    select_tools([tool])
    print(Path(TARGET_FILES[tool]).expanduser())
    return EXIT_OK


def cmd_print_marker(tool: str) -> int:
    select_tools([tool])
    print(MARKER_PREFIXES[tool])
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    summary = (__doc__ or "").strip().split("\n", 1)[0]
    parser = argparse.ArgumentParser(description=summary)
    parser.add_argument("--host", metavar="SPEC",
                        help="host profile: a bare NAME (repo hosts/NAME.jsonc"
                             " first, then overlay hosts/NAME.jsonc) or an"
                             " absolute path to a profile file (default: none)")
    parser.add_argument("--repo", metavar="DIR",
                        help="repository root (default: the script's parent)")
    parser.add_argument("--custom-dir", metavar="DIR",
                        help="custom overlay folder for the Codex prompt"
                             " (default: $CUSTOM_LLM_DIR, else the repository's"
                             " sibling custom_llm)")
    parser.add_argument("--check", action="store_true",
                        help="print a diff per drifted target, write nothing")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the same diff as --check, write nothing")
    parser.add_argument("--verify", action="store_true",
                        help="load the composed opencode config with the opencode"
                             " binary before installing; alone, install nothing")
    parser.add_argument("--backup-if-foreign", action="store_true",
                        help="rename a foreign target to <target>.bak[.N] before"
                             " replacing it")
    parser.add_argument("--pull", action="store_true",
                        help="print the host profile's pull entries")
    parser.add_argument("--print-target", metavar="TOOL",
                        help="print TOOL's target path and exit")
    parser.add_argument("--print-marker", metavar="TOOL",
                        help="print the marker that identifies a generated"
                             " TOOL target and exit")
    parser.add_argument("tools", nargs="*", metavar="TOOL",
                        help="opencode, claude, or codex (default: all)")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    default_repo = Path(__file__).resolve().parent.parent
    repo = Path(args.repo).resolve() if args.repo else default_repo
    spec = None if args.host in (None, GENERAL_ONLY) else args.host
    try:
        if args.print_target is not None:
            return cmd_print_target(args.print_target)
        if args.print_marker is not None:
            return cmd_print_marker(args.print_marker)
        custom_dir = resolve_custom_dir(repo, args.custom_dir)
        host_path = resolve_host_path(repo, spec, custom_dir)
        host = load_host(host_path)
        if args.pull:
            return cmd_pull(host)
        tools = select_tools(args.tools)
        # Only the Codex target consumes the overlay text; a broken AGENTS.md
        # must not block a render of the other tools.
        custom_text = ""
        if "codex" in tools:
            custom_text = custom_prompt(custom_dir)
        if args.check:
            return cmd_check(repo, host_path, host, tools, custom_text)
        if args.dry_run:
            return cmd_dry_run(repo, host_path, host, tools, custom_text)
        host_label = None if host_path is None else profile_label(repo, host_path)
        rendered = render_all(tools, repo, host_label, host, custom_text)
        # Without --backup-if-foreign, `--verify` is a report: compose, verify,
        # install nothing. With it, verify is the install path's first step.
        if args.verify and not args.backup_if_foreign:
            return cmd_verify(rendered)
        # An explicit `--host none` is a deliberate downgrade; a missing or
        # empty --host is not, so only the latter is guarded.
        guard = not spec and args.host != GENERAL_ONLY
        return cmd_install(
            rendered, args.backup_if_foreign, args.verify, guard, repo
        )
    except ConfigError as exc:
        print(f"render-configs: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
