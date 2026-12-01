"use client"
import { useEffect, useState } from "react"
import { apiClient, type Agent } from "@/src/lib/api-client"

export default function AdminPage() {
  const [agents, setAgents] = useState<Agent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiClient.getAgents()
      .then(setAgents)
      .catch(() => setError("Failed to load agents"))
      .finally(() => setLoading(false))
  }, [])

  async function handleDelete(id: number) {
    try {
      await apiClient.deleteAgent(id)
      setAgents((prev) => prev.filter((a) => a.id !== id))
    } catch {
      setError("Failed to delete agent")
    }
  }

  if (loading) return <p>Loading…</p>
  if (error) return <p role="alert" style={{ color: "#ef4444" }}>{error}</p>

  return (
    <main style={{ padding: "24px" }}>
      <h1 style={{ marginBottom: "24px", fontSize: "20px", fontWeight: 700 }}>Admin — Agents</h1>

      <table
        data-testid="agent-table"
        style={{ width: "100%", borderCollapse: "collapse", fontSize: "14px" }}
      >
        <thead>
          <tr style={{ background: "#f1f5f9" }}>
            <th style={th}>ID</th>
            <th style={th}>Name</th>
            <th style={th}>Role</th>
            <th style={th}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {agents.map((a) => (
            <tr key={a.id} data-testid="agent-row" style={{ borderBottom: "1px solid #e2e8f0" }}>
              <td style={td}>{a.id}</td>
              <td style={td}>{a.name}</td>
              <td style={td}>{a.role_scrum}</td>
              <td style={td}>
                <button
                  data-testid={`delete-agent-${a.id}`}
                  onClick={() => handleDelete(a.id)}
                  style={{
                    padding: "4px 10px",
                    background: "#ef4444",
                    color: "white",
                    border: "none",
                    borderRadius: "4px",
                    cursor: "pointer",
                    fontSize: "12px",
                  }}
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {agents.length === 0 && (
        <p style={{ color: "#94a3b8", marginTop: "16px" }}>No agents registered.</p>
      )}
    </main>
  )
}

const th: React.CSSProperties = {
  textAlign: "left",
  padding: "8px 12px",
  fontWeight: 600,
  color: "#64748b",
  fontSize: "12px",
  textTransform: "uppercase",
}

const td: React.CSSProperties = {
  padding: "10px 12px",
  color: "#334155",
}
