#!/bin/sh
# Agent-events hook script: notify when an agent stops or asks.
#
# Reads one event record (IF-0009) on stdin. Delivers a desktop notification on
# macOS (osascript) or Linux with libnotify (notify-send, used by Ubuntu GNOME
# and sway with mako/swaync), and falls back to setting the terminal title with
# OSC 0 on the controlling tty. Never fails the hook: always exits 0.
#
# The message is: "<Tool> — <label>" / project (and session title) / body.
# AGENT_NOTIFY_BACKEND overrides the order: osascript | notify-send | tty | none.

set -u

APP_TITLE="agent-events"
TITLE_PREFIX="agent-events"

# Print six lines: title, subtitle, body, then their AppleScript-escaped copies.
read_record() {
  python3 -c '
import json, os, subprocess, sys

try:
    record = json.loads(sys.argv[1])
except Exception:
    sys.exit(0)
if not isinstance(record, dict):
    sys.exit(0)

event = record.get("event", "")
tool = record.get("tool", "")
cwd = record.get("cwd") or ""
title = record.get("title") or ""
data = record.get("data") if isinstance(record.get("data"), dict) else {}

tool_names = {"opencode": "OpenCode", "claude": "Claude Code", "codex": "Codex"}
labels = {
    "agent.ask": "Needs answer",
    "permission.ask": "Needs approval",
    "agent.stop": "Stopped",
}
label = labels.get(event, "")
if not label:
    sys.exit(0)
if event == "agent.stop":
    outcome = data.get("outcome", "ok")
    if outcome == "failed":
        label = "Failed"
    elif outcome == "interrupted":
        label = "Interrupted"

def clean(text):
    kept = "".join(ch for ch in text if ord(ch) >= 32 and ord(ch) != 127)
    return " ".join(kept.split())[:300]

def apple(text):
    return text.replace("\\", "\\\\").replace("\"", "\\\"")

def project_name(directory):
    if not directory:
        return ""
    root = ""
    try:
        result = subprocess.run(
            ["git", "-C", directory, "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        if result.returncode == 0:
            root = result.stdout.decode("utf-8", "replace").strip()
    except Exception:
        root = ""
    path = (root or directory).rstrip("/")
    return os.path.basename(path) or path

body = ""
if event == "agent.ask":
    questions = data.get("questions")
    if isinstance(questions, list) and questions:
        first = questions[0] if isinstance(questions[0], dict) else {}
        body = first.get("question") or first.get("header") or ""
elif event == "permission.ask":
    tool_name = data.get("tool")
    subject = cwd or title or event
    if isinstance(tool_name, str) and tool_name:
        body = "%s: %s" % (tool_name, subject)
    else:
        body = subject
if not body:
    body = title or cwd or event

headline = "%s — %s" % (tool_names.get(tool, tool) or "Agent", label)
project = project_name(cwd)
subtitle = project
if title and body != title:
    subtitle = "%s · %s" % (project, title) if project else title

for text in (headline, subtitle, body):
    print(clean(text))
for text in (headline, subtitle, body):
    print(apple(clean(text)))
' "$1"
}

notify_macos() {
  osascript -e "display notification \"$3\" with title \"$1\" subtitle \"$2\"" >/dev/null 2>&1
}

notify_linux() {
  notify-send --app-name "$APP_TITLE" -- "$1" "$2" >/dev/null 2>&1
}

notify_tty() {
  if ( : > /dev/tty ) 2>/dev/null; then
    { printf '\033]0;%s\007' "$TITLE_PREFIX: $1" > /dev/tty; } 2>/dev/null
  fi
  return 0
}

payload="$(cat 2>/dev/null || true)"
[ -n "$payload" ] || exit 0
fields="$(read_record "$payload" 2>/dev/null)" || exit 0
[ -n "$fields" ] || exit 0
title=""
subtitle=""
body=""
esc_title=""
esc_subtitle=""
esc_body=""
{
  IFS= read -r title
  IFS= read -r subtitle
  IFS= read -r body
  IFS= read -r esc_title
  IFS= read -r esc_subtitle
  IFS= read -r esc_body
} <<EOF
$fields
EOF

summary="$title"
[ -n "$subtitle" ] && summary="$title — $subtitle"

backend="${AGENT_NOTIFY_BACKEND:-}"
if [ -z "$backend" ]; then
  if command -v osascript >/dev/null 2>&1; then
    backend="osascript"
  elif command -v notify-send >/dev/null 2>&1; then
    backend="notify-send"
  else
    backend="tty"
  fi
fi

case "$backend" in
  osascript) notify_macos "$esc_title" "$esc_subtitle" "$esc_body" ;;
  notify-send) notify_linux "$summary" "$body" ;;
  tty) notify_tty "$summary" ;;
  none) ;;
esac
exit 0
