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
  const value = event?.location?.directory ?? event?.data?.location?.directory ?? event?.data?.directory
  return typeof value === "string" ? value : undefined
}

function handle(event: any) {
  const type = event?.type
  const sessionID = sessionOf(event)
  if (!sessionID) return

  const base: Payload = { session_id: sessionID }
  const cwd = directoryOf(event)
  if (cwd) base.cwd = cwd

  switch (type) {
    case "session.created": {
      const session = event?.data?.session ?? event?.data ?? event
      const payload: Payload = { ...base }
      if (typeof session?.title === "string") payload.title = session.title
      if (typeof session?.parentID === "string") payload.parent_id = session.parentID
      emit("session.start", payload)
      return
    }
    case "session.deleted":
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
    await ctx.tool.hook("execute.before", (event: any) => {
      try {
        if (event?.tool !== QUESTION_TOOL) return
        const payload: Payload = {
          session_id: event?.sessionID ?? event?.context?.sessionID ?? "",
          data: { questions: event?.input?.questions ?? [] },
        }
        const cwd = event?.context?.directory ?? event?.cwd
        if (typeof cwd === "string") payload.cwd = cwd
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
            handle(event)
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
