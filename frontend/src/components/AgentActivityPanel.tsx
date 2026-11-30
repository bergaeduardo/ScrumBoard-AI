"use client"
import { useEffect, useState } from "react"
import { useBoardEvents } from "@/src/hooks/useBoardEvents"

interface AgentActivity {
  agentId: string
  ticketId: string
  ticketTitle: string
  hasConflict: boolean
}

interface Props {
  boardId: number
}

export function AgentActivityPanel({ boardId }: Props) {
  const [activities, setActivities] = useState<AgentActivity[]>([])
  const { events, connected } = useBoardEvents(boardId)

  // Fetch initial in-progress state from conflicts endpoint
  useEffect(() => {
    fetch(`/api/boards/${boardId}/conflicts`)
      .then(r => r.ok ? r.json() : [])
      .then((conflicts: Array<{ ticket_a: { id: string; title: string; assignee_id: string }; ticket_b: { id: string; title: string; assignee_id: string } }>) => {
        const conflictIds = new Set<string>()
        conflicts.forEach(c => {
          conflictIds.add(c.ticket_a.id)
          conflictIds.add(c.ticket_b.id)
        })
        setActivities(prev => prev.map(a => ({
          ...a,
          hasConflict: conflictIds.has(a.ticketId),
        })))
      })
      .catch(() => {})
  }, [boardId])

  // Apply live events
  useEffect(() => {
    const last = events[events.length - 1]
    if (!last) return

    if (last.event_type === "ticket_claimed" && last.ticket_id && last.actor_id) {
      setActivities(prev => {
        const existing = prev.findIndex(a => a.agentId === String(last.actor_id))
        const entry: AgentActivity = {
          agentId: String(last.actor_id),
          ticketId: last.ticket_id as string,
          ticketTitle: last.ticket_id as string,
          hasConflict: false,
        }
        if (existing >= 0) {
          return prev.map((a, i) => i === existing ? entry : a)
        }
        return [...prev, entry]
      })
    }

    if (last.event_type === "ticket_conflict" && last.ticket_id) {
      setActivities(prev =>
        prev.map(a =>
          a.ticketId === last.ticket_id ? { ...a, hasConflict: true } : a
        )
      )
    }
  }, [events])

  return (
    <aside
      data-testid="agent-activity-panel"
      style={{
        width: "240px",
        background: "#f8fafc",
        border: "1px solid #e2e8f0",
        borderRadius: "8px",
        padding: "12px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "12px" }}>
        <h2 style={{ margin: 0, fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569" }}>
          Agent Activity
        </h2>
        <span
          data-testid="sse-status"
          style={{
            width: "8px",
            height: "8px",
            borderRadius: "50%",
            background: connected ? "#10b981" : "#94a3b8",
            flexShrink: 0,
          }}
          title={connected ? "Live" : "Connecting…"}
        />
      </div>

      {activities.length === 0 ? (
        <p style={{ fontSize: "13px", color: "#94a3b8", margin: 0 }}>No active agents</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "8px" }}>
          {activities.map(a => (
            <li
              key={a.agentId}
              data-testid={`agent-activity-${a.agentId}`}
              style={{
                padding: "8px",
                background: "white",
                borderRadius: "6px",
                border: a.hasConflict ? "2px solid #f59e0b" : "1px solid #e2e8f0",
                fontSize: "13px",
              }}
            >
              <div style={{ fontWeight: 600, color: "#334155" }}>{a.agentId}</div>
              <div style={{ color: "#64748b", marginTop: "2px" }}>
                {a.hasConflict && (
                  <span data-testid={`conflict-agent-${a.agentId}`} style={{ color: "#f59e0b", marginRight: "4px" }}>⚡</span>
                )}
                {a.ticketTitle}
              </div>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
