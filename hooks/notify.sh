#!/bin/sh
# Agent-events hook script: notify when an agent stops or asks.
#
# Reads one event record (IF-0009) on stdin. Delivers a desktop notification on
# macOS (osascript) or Linux with libnotify (notify-send, used by Ubuntu GNOME
# and sway with mako/swaync), and falls back to setting the terminal title with
# OSC 0 on the controlling tty. Never fails the hook: always exits 0.
#
# AGENT_NOTIFY_BACKEND overrides the order: osascript | notify-send | tty | none.

set -u

APP_TITLE="agent-events"
TITLE_PREFIX="agent-events"

# Print four lines: title, body, AppleScript-escaped title, escaped body.
read_record() {
  python3 -c '
import json, sys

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

body = ""
questions = data.get("questions")
if event == "agent.ask" and isinstance(questions, list) and questions:
    first = questions[0] if isinstance(questions[0], dict) else {}
    body = first.get("question") or first.get("header") or ""
if not body:
    body = title or cwd or event
if event == "permission.ask":
    tool_name = data.get("tool")
    if isinstance(tool_name, str) and tool_name:
        body = "%s: %s" % (tool_name, body)

headline = "%s — %s" % (label, tool) if tool else label

def clean(text):
    kept = "".join(ch for ch in text if ord(ch) >= 32 and ord(ch) != 127)
    return " ".join(kept.split())[:300]

def apple(text):
    return text.replace("\\\\", "\\\\\\\\").replace("\"", "\\\\\"")

title_text = clean(headline)
body_text = clean(body)
print(title_text)
print(body_text)
print(apple(title_text))
print(apple(body_text))
' "$1"
}

notify_macos() {
  osascript -e "display notification \"$2\" with title \"$APP_TITLE\" subtitle \"$1\"" >/dev/null 2>&1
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

deliver() {
  title="$1"
  body="$2"
  backend="${AGENT_NOTIFY_BACKEND:-}"
  if [ -n "$backend" ]; then
    case "$backend" in
      osascript) notify_macos "$title" "$body" ;;
      notify-send) notify_linux "$title" "$body" ;;
      tty) notify_tty "$title" ;;
      none) ;;
    esac
    return 0
  fi
  if command -v osascript >/dev/null 2>&1; then
    notify_macos "$title" "$body"
    return 0
  fi
  if command -v notify-send >/dev/null 2>&1; then
    notify_linux "$title" "$body"
    return 0
  fi
  notify_tty "$title"
}

payload="$(cat 2>/dev/null || true)"
[ -n "$payload" ] || exit 0
fields="$(read_record "$payload" 2>/dev/null)" || exit 0
[ -n "$fields" ] || exit 0
title=""
body=""
esc_title=""
esc_body=""
{
  IFS= read -r title
  IFS= read -r body
  IFS= read -r esc_title
  IFS= read -r esc_body
} <<EOF
$fields
EOF
if [ "${AGENT_NOTIFY_BACKEND:-}" = "osascript" ] || \
   { [ -z "${AGENT_NOTIFY_BACKEND:-}" ] && command -v osascript >/dev/null 2>&1; }; then
  deliver "$esc_title" "$esc_body"
else
  deliver "$title" "$body"
fi
exit 0
