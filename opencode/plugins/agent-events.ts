import { spawn } from "node:child_process"
import { homedir } from "node:os"
import { join } from "node:path"
import { Plugin } from "@opencode/plugin"

const CONFIG_HOME = process.env.XDG_CONFIG_HOME || join(homedir(), ".config")
const SCRIPT = join(CONFIG_HOME, "agent-events", "agent-events.py")
const TOOL = "opencode"
const QUESTION_TOOL = "question"

const SUBSCRIBED_EVENTS = [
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
] as const

type Payload = {
  session_id: string
  cwd?: string
  title?: string
  parent_id?: string
  data?: Record<string, unknown>
}

type SessionMeta = {
  directory: string
  title?: string
}

function emit(event: string, payload: Payload) {
  try {
    const child = spawn("python3", [SCRIPT, "emit", "--tool", TOOL, "--event", event], {
      stdio: ["pipe", "ignore", "ignore"],
      detached: true,
    })
    child.on("error", () => {})
    child.stdin.on("error", () => {})
    child.stdin.end(JSON.stringify(payload))
    child.unref()
  } catch {
    // Observe-only: a failed emit must never affect the tool or the session.
  }
}

function sessionOf(event: any): string {
  const value = event?.sessionID ?? event?.data?.sessionID ?? event?.data?.session_id
  return typeof value === "string" ? value : ""
}

function directoryOf(event: any): string | undefined {
  const value =
    event?.context?.directory ??
    event?.cwd ??
    event?.location?.directory ??
    event?.data?.location?.directory ??
    event?.data?.directory
  return typeof value === "string" && value ? value : undefined
}

// One server loads the plugin once per location, and every instance sees every
// session event. The session's own location decides which instance emits.
// Session info also supplies the cwd and title that execution events lack.
async function resolveSession(
  ctx: any,
  sessionID: string,
  event: any,
  known: Map<string, SessionMeta>,
): Promise<SessionMeta | null> {
  const cached = known.get(sessionID)
  try {
    const info = await ctx.session.get({ sessionID })
    const directory =
      typeof info?.location?.directory === "string" && info.location.directory
        ? info.location.directory
        : cached?.directory
    if (!directory) return null
    const title =
      typeof info?.title === "string" && info.title ? info.title : cached?.title
    const meta: SessionMeta = title ? { directory, title } : { directory }
    known.set(sessionID, meta)
    return meta
  } catch {
    if (cached) return cached
    const directory = directoryOf(event)
    return directory ? { directory } : null
  }
}

function basePayload(sessionID: string, meta: SessionMeta): Payload {
  const payload: Payload = { session_id: sessionID, cwd: meta.directory }
  if (meta.title) payload.title = meta.title
  return payload
}

async function handle(
  ctx: any,
  event: any,
  ownDirectory: string,
  known: Map<string, SessionMeta>,
) {
  const type = event?.type
  const sessionID = sessionOf(event)
  if (!sessionID) return

  const meta = await resolveSession(ctx, sessionID, event, known)
  if (!meta || meta.directory !== ownDirectory) return
  const base = basePayload(sessionID, meta)

  switch (type) {
    case "session.created": {
      const payload: Payload = { ...base }
      if (typeof event?.data?.parentID === "string") payload.parent_id = event.data.parentID
      emit("session.start", payload)
      return
    }
    case "session.deleted":
      known.delete(sessionID)
      emit("session.end", base)
      return
    case "session.execution.started":
      emit("turn.start", base)
      return
    case "session.execution.succeeded":
      emit("agent.stop", { ...base, data: { outcome: "ok" } })
      return
    case "session.execution.failed":
      emit("agent.stop", { ...base, data: { outcome: "failed" } })
      return
    case "session.execution.interrupted":
      emit("agent.stop", { ...base, data: { outcome: "interrupted" } })
      return
    case "permission.asked":
      emit("permission.ask", { ...base, data: { tool: toolOf(event) } })
      return
    case "permission.replied":
    case "form.replied":
    case "form.cancelled":
      emit("turn.resume", base)
      return
  }
}

function toolOf(event: any): string | null {
  const value = event?.data?.tool ?? event?.data?.action ?? event?.tool
  return typeof value === "string" ? value : null
}

export default Plugin.define({
  id: "agent-events",
  async setup(ctx) {
    const ownDirectory = ctx.location.directory
    const known = new Map<string, SessionMeta>()

    await ctx.tool.hook("execute.before", async (event: any) => {
      try {
        if (event?.tool !== QUESTION_TOOL) return
        const sessionID = event?.sessionID ?? event?.context?.sessionID ?? ""
        if (!sessionID) return
        const meta = await resolveSession(ctx, sessionID, event, known)
        if (!meta || meta.directory !== ownDirectory) return
        const payload = basePayload(sessionID, meta)
        payload.data = { questions: event?.input?.questions ?? [] }
        emit("agent.ask", payload)
      } catch {
        // Observe-only.
      }
    })

    const controller = new AbortController()
    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({
          types: [...SUBSCRIBED_EVENTS],
          signal: controller.signal,
        })) {
          try {
            await handle(ctx, event, ownDirectory, known)
          } catch {
            // Observe-only.
          }
        }
      } catch {
        // The subscription ends on plugin unload or stream failure.
      }
    })()

    return () => controller.abort()
  },
})
