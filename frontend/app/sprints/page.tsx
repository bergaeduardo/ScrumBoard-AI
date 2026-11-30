"use client"
import { useState, useEffect } from "react"
import { apiClient, type Sprint } from "@/src/lib/api-client"

const BOARD_ID = 1

const STATUS_BADGE: Record<string, { label: string; color: string }> = {
  planned: { label: "Planned", color: "#64748b" },
  active: { label: "Active", color: "#16a34a" },
  closed: { label: "Closed", color: "#9ca3af" },
}

export default function SprintsPage() {
  const [sprints, setSprints] = useState<Sprint[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [name, setName] = useState("")
  const [startDate, setStartDate] = useState("")
  const [endDate, setEndDate] = useState("")
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  async function load() {
    try {
      setLoading(true)
      setSprints(await apiClient.getSprints(BOARD_ID))
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load sprints")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim()) return
    setCreating(true)
    setCreateError(null)
    try {
      const sprint = await apiClient.createSprint(BOARD_ID, {
        name: name.trim(),
        start_date: startDate || null,
        end_date: endDate || null,
      })
      setSprints(prev => [...prev, sprint])
      setName("")
      setStartDate("")
      setEndDate("")
    } catch (e) {
      setCreateError(e instanceof Error ? e.message : "Failed to create sprint")
    } finally {
      setCreating(false)
    }
  }

  async function handlePatch(sprintId: number, status: string) {
    try {
      const updated = await apiClient.patchSprint(sprintId, status)
      setSprints(prev => prev.map(s => s.id === sprintId ? updated : s))
    } catch {
      alert("Failed to update sprint status")
    }
  }

  if (loading) return <main style={{ padding: "24px" }}><p>Loading…</p></main>
  if (error) return <main style={{ padding: "24px" }}><p role="alert">{error}</p></main>

  return (
    <main style={{ padding: "24px", maxWidth: "800px", margin: "0 auto" }}>
      <h1 style={{ fontSize: "20px", fontWeight: 700, marginBottom: "24px" }}>Sprint Management</h1>

      <section style={{ marginBottom: "32px" }}>
        <h2 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "12px" }}>Sprints</h2>
        {sprints.length === 0 && <p style={{ color: "#64748b" }}>No sprints yet.</p>}
        <table data-testid="sprints-table" style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ background: "#f8fafc", fontSize: "12px", textTransform: "uppercase", color: "#64748b" }}>
              <th style={th}>ID</th>
              <th style={th}>Goal</th>
              <th style={th}>Starts</th>
              <th style={th}>Ends</th>
              <th style={th}>Status</th>
              <th style={th}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {sprints.map(s => {
              const badge = STATUS_BADGE[s.status] ?? { label: s.status, color: "#64748b" }
              return (
                <tr key={s.id} style={{ borderBottom: "1px solid #e2e8f0" }}>
                  <td style={td}>{s.id}</td>
                  <td style={td}>{s.goal ?? "—"}</td>
                  <td style={td}>{s.starts_at ?? "—"}</td>
                  <td style={td}>{s.ends_at ?? "—"}</td>
                  <td style={td}>
                    <span style={{ color: badge.color, fontWeight: 600, fontSize: "13px" }}>{badge.label}</span>
                  </td>
                  <td style={td}>
                    {s.status === "planned" && (
                      <button
                        data-testid={`activate-sprint-${s.id}`}
                        onClick={() => handlePatch(s.id, "active")}
                        style={btnPrimary}
                      >
                        Activate
                      </button>
                    )}
                    {s.status === "active" && (
                      <button
                        data-testid={`close-sprint-${s.id}`}
                        onClick={() => handlePatch(s.id, "closed")}
                        style={btnSecondary}
                      >
                        Close
                      </button>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </section>

      <section>
        <h2 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "12px" }}>Create Sprint</h2>
        <form data-testid="create-sprint-form" onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: "12px", maxWidth: "400px" }}>
          {createError && <p role="alert" style={{ color: "#ef4444" }}>{createError}</p>}
          <label style={labelStyle}>
            <span>Goal / Name *</span>
            <input
              data-testid="sprint-name-input"
              value={name}
              onChange={e => setName(e.target.value)}
              required
              style={inputStyle}
            />
          </label>
          <label style={labelStyle}>
            <span>Start Date</span>
            <input data-testid="sprint-start-input" type="date" value={startDate} onChange={e => setStartDate(e.target.value)} style={inputStyle} />
          </label>
          <label style={labelStyle}>
            <span>End Date</span>
            <input data-testid="sprint-end-input" type="date" value={endDate} onChange={e => setEndDate(e.target.value)} style={inputStyle} />
          </label>
          <button type="submit" data-testid="create-sprint-btn" disabled={creating} style={{ ...btnPrimary, alignSelf: "flex-start" }}>
            {creating ? "Creating…" : "Create Sprint"}
          </button>
        </form>
      </section>
    </main>
  )
}

const th: React.CSSProperties = { padding: "8px 12px", textAlign: "left", fontWeight: 600 }
const td: React.CSSProperties = { padding: "8px 12px" }
const btnPrimary: React.CSSProperties = { padding: "4px 10px", background: "#3b82f6", color: "white", border: "none", borderRadius: "4px", cursor: "pointer", fontSize: "13px", fontWeight: 600 }
const btnSecondary: React.CSSProperties = { padding: "4px 10px", background: "#f1f5f9", color: "#334155", border: "1px solid #e2e8f0", borderRadius: "4px", cursor: "pointer", fontSize: "13px" }
const labelStyle: React.CSSProperties = { display: "flex", flexDirection: "column", gap: "4px", fontSize: "14px", fontWeight: 500 }
const inputStyle: React.CSSProperties = { padding: "6px 8px", border: "1px solid #e2e8f0", borderRadius: "4px", fontSize: "14px" }
