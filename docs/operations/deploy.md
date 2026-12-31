The real-environment install procedure is in `build.md` and in the repo
`README.md`; the suite deploys nothing. The agent-events hooks below are
installed by that same `setup.sh` path.

## Agent events hooks

1. `bash setup.sh link opencode,claude,codex --host <spec>` installs the
   `~/.config/agent-events/agent-events.py` symlink, the Claude hook entries in
   `~/.claude/settings.json`, the Codex hook tables in `~/.codex/config.toml`,
   and the OpenCode plugin. Config, skill, and agent changes reload without a
   restart. After changing plugin code (`opencode/plugins/*.ts`), run
   `opencode service restart`: in OpenCode 2.2.6 the file watcher and
   `POST /api/location/reload` log `loading plugin` but reuse the already
   loaded module, so a fresh service process is required. The other pieces need
   no restart: `agent-events.py` and `notify.sh` are spawned per event and the
   script config is read on each emit. `setup.sh link` prints this reminder
   when `opencode` is on `PATH`.
2. Codex: run `/hooks` once, review the installed entries, and trust them.
   A changed entry is skipped until trusted again.
3. `setup.sh link` installs the shipped default config
   `~/.config/agent-events/defaults.json` (repo `hooks/agent-events.json`), so
   `notify.sh` runs on `agent.stop`, `agent.ask`, and `permission.ask` with no
   further step. Optional: write `~/.config/agent-events/config.json` to add
   scripts; its entries run after the default entries (IF-0009).
4. Manual check that the tool fires the hook (not covered by the suite):
   trigger a turn end or a question in each tool, then
   `python3 ~/.config/agent-events/agent-events.py monitor` and confirm the
   session's row shows `STOPPED` or `NEEDS-ANSWER`; answer the question or
   approve the tool call and confirm the row returns to `WORKING`
   (`turn.resume`).
5. Codex payload check: run one Codex turn with a question and one approval,
   then read the newest `~/.local/state/agent-events/codex-*.jsonl` lines.
   `session_id` must not be `unknown` and `data.questions` must not be empty;
   if they are, RISK-EVT-4 applies and the field mapping in IF-0008 needs the
   real field names.
6. OpenCode payload check: ask a question in OpenCode and confirm the record's
   `data.questions` is non-empty (RISK-EVT-3) and the file is
   `opencode-<session>.jsonl`, not `opencode-unknown.jsonl`. Also confirm a
   turn end writes one `agent.stop` record (not one per loaded location) with
   `cwd` and `title` filled.

Known limits: Codex failed turns are not reported (no `StopFailure` hook);
Codex `request_user_input` is Plan-mode gated; OpenCode's plugin is dropped by
a `--group` link like `agent-identity`.
