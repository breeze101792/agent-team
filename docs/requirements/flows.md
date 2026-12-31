# Flows

## F1 — Run the suite

- **Trigger:** the developer runs `python3 -m unittest discover tests`.
- **Happy path:** each case builds a sandbox, runs the real scripts, asserts,
  tears the sandbox down. Exit 0 when every case passes.
- **Failure:** `unittest` prints the failing assertion plus the captured
  command, exit code, stdout and stderr. Exit 1.

## F2 — Rehearse a change before applying it to the real environment

- **Trigger:** any edit to `setup.sh`, the two scripts, an agent file, or a host
  profile.
- **Steps:**
  1. Run the suite; it must be green.
  2. On the real machine, `bash setup.sh render --host <host> --check` — drift
     report, writes nothing.
  3. `bash setup.sh link <tools> --host <host> --dry-run` — preview, writes
     nothing.
  4. Only then run the real `link` / `render`.
- **Failure:** a red case stops the flow before step 2. Step 2 exiting 1 means
  the installed configs differ from the repo: expected after an edit, inspect
  the masked diff. Step 2 exiting 2 means compose/validate/verify failed: do not
  apply.

## F3 — Add a case

1. Pick the next free `T-####` in `testing/cases.md`.
2. Write the case against the harness interface in
   `architecture/modules/harness.md`; no setup code outside the harness.
3. Map the case to its requirement in `testing/trace.md`.
4. Run it; then run the whole suite to prove the new case does not leak state.

## F4 — Triage a failure

- The failure message carries argv, cwd, exit code, stdout, stderr.
- With `KEEP_SANDBOX=1` the sandbox survives and its path is printed; inspect
  `repo/`, `home/`, `bin/`, `*.log`.
- A guard error (`HarnessError`) means the sandbox was not isolated: the case
  does not run at all. Never weaken a guard to make a case pass.

## F5 — Add host-specific prompt text or skills

- **Trigger:** the machine needs its own system-prompt text, personal skills,
  or a private host profile, outside this repo.
- **Steps:**
  1. Create `<repo>/../custom_llm/AGENTS.md` (plain markdown),
     `<repo>/../custom_llm/skills/<name>/SKILL.md`, and/or
     `<repo>/../custom_llm/hosts/<name>.jsonc`, or point `CUSTOM_LLM_DIR` at
     another folder (F-OVL-4 in `features/custom-llm.md`).
  2. `bash setup.sh list-hosts` to see the host rows and their specs.
  3. `bash setup.sh link opencode,claude,codex --host <spec> --dry-run`.
  4. `bash setup.sh link opencode,claude,codex --host <spec>` and restart the
     tools. The picker (`setup.sh ui`) lists the same hosts with an origin tag.
- **Failure:** a name collision with a repo skill exits 1 with
  `Custom skill name collision: <name>`; nothing from the overlay is linked
  until the name is changed. A host spec that does not resolve exits 1 with
  `Unknown host: <spec> (...)`.
- **Codex note:** Codex has no include file; its prompt text is rendered into
  `~/.codex/config.toml`. Editing `AGENTS.md` later needs
  `setup.sh render --host <spec>` (or another `link`).

## F6 — Run a script when an agent stops or asks

- **Trigger:** the user wants a notification or action when an agent finishes
  its turn or asks a question.
- **Steps:**
  1. `setup.sh link opencode,claude,codex --host <spec>` installs the hook
     entries and the `~/.config/agent-events/agent-events.py` symlink.
  2. On Codex, run `/hooks` once and trust the installed entries.
  3. Notifications work with no extra step: `setup.sh link` installs the repo
     default `~/.config/agent-events/defaults.json` mapping `agent.stop`,
     `agent.ask`, and `permission.ask` to `notify.sh`. To add a script, write
     `~/.config/agent-events/config.json` (or `<overlay>/agent-events.json`),
     e.g. `{"scripts": {"agent.ask": [{"cmd": ["/path/my-hook.sh"],
     "timeout_s": 5}]}}`; its entries run after the default entries for that
     event.
  4. Work as usual; each mapped event runs its scripts with the record on stdin.
- **Failure:** a script that exits non-zero or exceeds `timeout_s` is ignored
  and killed; the agent is unaffected. `emit` writes nothing on error, so a
  silent hook means check the state directory and the config JSON.

## F7 — Check which session needs attention

- **Trigger:** the user has several agent windows open and wants to know which
  one waits for approval or an answer.
- **Steps:** run `agent-events.py monitor` (or `watch -n 5 …`); rows with
  `NEEDS-APPROVAL` or `NEEDS-ANSWER` are at the top, `STALE` marks a session
  whose last event is over 900 s old.
- **Failure:** a missing state directory prints `no sessions`; a session that
  was killed without an end event turns `STALE` after 900 s, then is pruned
  after 7 days.
