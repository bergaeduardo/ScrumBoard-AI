"use client"
import { useState, useEffect } from "react"
import { apiClient, type Agent, type AgentStats } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"

interface AgentRow extends Agent {
  stats?: AgentStats
  loadingStats?: boolean
}

export default function AgentsPage() {
  const [agents, setAgents] = useState<AgentRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [conflicts, setConflicts] = useState<Set<number>>(new Set())

  useEffect(() => {
    async function load() {
      try {
        const list = await apiClient.getAgents()
        setAgents(list.map(a => ({ ...a, loadingStats: true })))

        const withStats = await Promise.all(
          list.map(async a => {
            try {
              const stats = await apiClient.getAgentStats(a.id)
              return { ...a, stats, loadingStats: false }
            } catch {
              return { ...a, loadingStats: false }
            }
          })
        )
        setAgents(withStats)

        // Detect conflicts from the board
        try {
          const conflictData = await fetch("/api/boards/1/conflicts").then(r => r.ok ? r.json() : [])
          const conflictAgentIds = new Set<number>()
          const tickets = await apiClient.getTickets()
          const inProgress = tickets.filter(t => t.status === "in_progress" && t.assignee_id !== null)
          const conflictTicketIds = new Set<string>(
            (conflictData as Array<{ ticket_a: string; ticket_b: string }>)
              .flatMap(c => [c.ticket_a, c.ticket_b])
          )
          inProgress.forEach(t => {
            if (t.assignee_id !== null && conflictTicketIds.has(t.id)) {
              conflictAgentIds.add(t.assignee_id)
            }
          })
          setConflicts(conflictAgentIds)
        } catch {
          // conflicts optional
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : dict.agentsPage.loadFailed)
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  if (loading) return <main style={{ padding: "24px" }}><p>{dict.common.loading}</p></main>
  if (error) return <main style={{ padding: "24px" }}><p role="alert">{error}</p></main>

  return (
    <main style={{ padding: "24px", maxWidth: "900px", margin: "0 auto" }}>
      <h1 style={{ fontSize: "20px", fontWeight: 700, marginBottom: "24px" }}>{dict.agentsPage.pageTitle}</h1>

      <table data-testid="agents-table" style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr style={{ background: "#f8fafc", fontSize: "12px", textTransform: "uppercase", color: "#64748b" }}>
            <th style={th}>{dict.agentsPage.colName}</th>
            <th style={th}>{dict.agentsPage.colRole}</th>
            <th style={th}>{dict.agentsPage.colCompleted}</th>
            <th style={th}>{dict.agentsPage.colSuccessRate}</th>
            <th style={th}>{dict.agentsPage.colAvgTime}</th>
            <th style={th}>{dict.agentsPage.colStatus}</th>
          </tr>
        </thead>
        <tbody>
          {agents.map(a => {
            const stats = a.stats
            const completed = stats?.completed ?? 0
            const claimed = stats?.claimed ?? 0
            const successRate = claimed > 0 ? Math.round((completed / claimed) * 100) : null
            const hasConflict = conflicts.has(a.id)

            return (
              <tr key={a.id} data-testid={`agent-row-${a.id}`} style={{ borderBottom: "1px solid #e2e8f0" }}>
                <td style={td}>
                  <span style={{ fontWeight: 600 }}>{a.name}</span>
                  {hasConflict && (
                    <span
                      data-testid={`conflict-badge-agent-${a.id}`}
                      title="Active conflict"
                      style={{
                        marginLeft: "8px", background: "#fef3c7", color: "#b45309",
                        padding: "1px 6px", borderRadius: "10px", fontSize: "11px", fontWeight: 700,
                      }}
                    >
                      ⚡ {dict.agentsPage.conflict}
                    </span>
                  )}
                </td>
                <td style={td}>
                  <span style={{ color: "#475569", fontSize: "13px" }}>{a.role_scrum}</span>
                </td>
                <td style={{ ...td, textAlign: "center" }}>
                  {a.loadingStats ? "…" : completed}
                </td>
                <td style={{ ...td, textAlign: "center" }}>
                  {a.loadingStats ? "…" : successRate !== null ? `${successRate}%` : "—"}
                </td>
                <td style={{ ...td, textAlign: "center" }}>
                  {a.loadingStats
                    ? "…"
                    : stats?.avg_seconds_to_complete != null
                    ? `${Math.round(stats.avg_seconds_to_complete)}s`
                    : "—"}
                </td>
                <td style={{ ...td, textAlign: "center" }}>
                  {hasConflict
                    ? <span style={{ color: "#b45309", fontWeight: 600, fontSize: "13px" }}>{dict.agentsPage.conflict}</span>
                    : <span style={{ color: "#16a34a", fontSize: "13px" }}>{dict.agentsPage.ok}</span>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>

      {agents.length === 0 && (
        <p style={{ color: "#64748b", marginTop: "16px" }}>{dict.agentsPage.noAgents}</p>
      )}
    </main>
  )
}

const th: React.CSSProperties = { padding: "10px 12px", textAlign: "left", fontWeight: 600 }
const td: React.CSSProperties = { padding: "10px 12px" }
