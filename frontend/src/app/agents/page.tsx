"use client"
import { useState, useEffect } from "react"
import { apiClient, type Agent, type AgentStats } from "@/src/lib/api-client"

interface AgentRow extends Agent {
  stats?: AgentStats
  activeConflicts?: number
  loading: boolean
}

export default function AgentsPage() {
  const [rows, setRows] = useState<AgentRow[]>([])
  const [pageLoading, setPageLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiClient.getAgents()
      .then(async agents => {
        const initial: AgentRow[] = agents.map(a => ({ ...a, loading: true }))
        setRows(initial)
        setPageLoading(false)

        const updated = await Promise.all(
          agents.map(async a => {
            try {
              const stats = await apiClient.getAgentStats(a.id)
              return { ...a, stats, loading: false }
            } catch {
              return { ...a, loading: false }
            }
          })
        )
        setRows(updated)
      })
      .catch(() => {
        setError("Failed to load agents")
        setPageLoading(false)
      })
  }, [])

  if (pageLoading) return <p data-testid="agents-loading">Loading…</p>
  if (error) return <p role="alert">{error}</p>

  return (
    <main style={{ padding: "32px", maxWidth: "1100px", margin: "0 auto" }}>
      <h1 style={{ fontSize: "24px", fontWeight: 700, marginBottom: "24px" }}>Agent Metrics</h1>

      <table
        data-testid="agents-table"
        style={{ width: "100%", borderCollapse: "collapse", fontSize: "14px" }}
      >
        <thead>
          <tr style={{ background: "#f8fafc", borderBottom: "2px solid #e2e8f0" }}>
            <th style={th}>Name</th>
            <th style={th}>Role</th>
            <th style={th}>Completed</th>
            <th style={th}>Success Rate</th>
            <th style={th}>Conflicts</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr
              key={row.id}
              data-testid={`agent-row-${row.id}`}
              style={{ borderBottom: "1px solid #e2e8f0" }}
            >
              <td style={td}>{row.name}</td>
              <td style={td}>
                <span style={{
                  display: "inline-block", padding: "2px 8px",
                  borderRadius: "12px", background: "#dbeafe", color: "#1e40af",
                  fontSize: "12px", fontWeight: 500,
                }}>
                  {row.role_scrum}
                </span>
              </td>
              <td style={{ ...td, textAlign: "center" }}>
                {row.loading ? "…" : (row.stats?.completed ?? 0)}
              </td>
              <td style={{ ...td, textAlign: "center" }}>
                {row.loading
                  ? "…"
                  : row.stats
                    ? `${(((row.stats.completed) / (row.stats.completed + row.stats.rejected || 1)) * 100).toFixed(0)}%`
                    : "—"
                }
              </td>
              <td style={{ ...td, textAlign: "center" }}>
                {(row.activeConflicts ?? 0) > 0
                  ? (
                    <span
                      data-testid={`conflict-badge-${row.id}`}
                      style={{
                        display: "inline-block", padding: "2px 8px",
                        borderRadius: "12px", background: "#fef3c7", color: "#92400e",
                        fontSize: "12px", fontWeight: 600,
                      }}
                    >
                      ⚡ {row.activeConflicts}
                    </span>
                  )
                  : <span style={{ color: "#94a3b8" }}>—</span>
                }
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {rows.length === 0 && (
        <p style={{ textAlign: "center", color: "#94a3b8", marginTop: "32px" }}>
          No agents registered yet.
        </p>
      )}
    </main>
  )
}

const th: React.CSSProperties = {
  padding: "10px 16px",
  textAlign: "left",
  fontWeight: 600,
  color: "#64748b",
  fontSize: "13px",
}

const td: React.CSSProperties = {
  padding: "12px 16px",
  color: "#1e293b",
}
