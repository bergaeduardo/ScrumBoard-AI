"use client"
import { useState, useEffect } from "react"
import { apiClient, type Sprint } from "@/src/lib/api-client"

const BOARD_ID = 1

function statusColor(status: string) {
  if (status === "active") return { bg: "#dcfce7", text: "#166534" }
  if (status === "closed") return { bg: "#f1f5f9", text: "#64748b" }
  return { bg: "#fef9c3", text: "#854d0e" }
}

export default function SprintsPage() {
  const [sprints, setSprints] = useState<Sprint[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [goal, setGoal] = useState("")
  const [startsAt, setStartsAt] = useState("")
  const [endsAt, setEndsAt] = useState("")
  const [capacity, setCapacity] = useState("")
  const [creating, setCreating] = useState(false)
  const [createErr, setCreateErr] = useState<string | null>(null)

  useEffect(() => {
    apiClient.getSprints(BOARD_ID)
      .then(data => { setSprints(data); setLoading(false) })
      .catch(() => { setError("Failed to load sprints"); setLoading(false) })
  }, [])

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    if (!goal.trim()) return
    setCreating(true)
    setCreateErr(null)
    try {
      const sprint = await apiClient.createSprint(BOARD_ID, {
        name: goal.trim(),
        start_date: startsAt || null,
        end_date: endsAt || null,
      })
      setSprints(prev => [...prev, sprint])
      setGoal(""); setStartsAt(""); setEndsAt(""); setCapacity("")
    } catch {
      setCreateErr("Failed to create sprint")
    } finally {
      setCreating(false)
    }
  }

  async function handlePatch(sprintId: number, status: string) {
    try {
      const updated = await apiClient.patchSprint(sprintId, status)
      setSprints(prev => prev.map(s => s.id === sprintId ? updated : s))
    } catch {
      alert(`Failed to ${status} sprint`)
    }
  }

  if (loading) return <p data-testid="sprints-loading">Loading…</p>
  if (error) return <p role="alert">{error}</p>

  return (
    <main style={{ padding: "32px", maxWidth: "900px", margin: "0 auto" }}>
      <h1 style={{ fontSize: "24px", fontWeight: 700, marginBottom: "24px" }}>Sprint Management</h1>

      <section style={{ marginBottom: "32px" }}>
        <h2 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "12px" }}>Create Sprint</h2>
        <form
          data-testid="create-sprint-form"
          onSubmit={handleCreate}
          style={{ display: "flex", flexDirection: "column", gap: "10px", maxWidth: "480px" }}
        >
          <input
            data-testid="sprint-goal-input"
            value={goal}
            onChange={e => setGoal(e.target.value)}
            placeholder="Sprint goal / name *"
            required
            style={inputStyle}
          />
          <div style={{ display: "flex", gap: "8px" }}>
            <input
              data-testid="sprint-starts-at"
              type="date"
              value={startsAt}
              onChange={e => setStartsAt(e.target.value)}
              style={{ ...inputStyle, flex: 1 }}
            />
            <input
              data-testid="sprint-ends-at"
              type="date"
              value={endsAt}
              onChange={e => setEndsAt(e.target.value)}
              style={{ ...inputStyle, flex: 1 }}
            />
          </div>
          <input
            data-testid="sprint-capacity"
            value={capacity}
            onChange={e => setCapacity(e.target.value)}
            placeholder="Capacity (story points)"
            type="number"
            style={inputStyle}
          />
          {createErr && <p role="alert" style={{ color: "#ef4444", margin: 0 }}>{createErr}</p>}
          <button
            type="submit"
            data-testid="create-sprint-btn"
            disabled={creating}
            style={{
              alignSelf: "flex-start", padding: "8px 20px",
              background: "#3b82f6", color: "white",
              border: "none", borderRadius: "4px",
              cursor: "pointer", fontWeight: 600,
            }}
          >
            {creating ? "Creating…" : "Create Sprint"}
          </button>
        </form>
      </section>

      <section>
        <h2 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "12px" }}>Sprints</h2>
        {sprints.length === 0 && (
          <p data-testid="no-sprints" style={{ color: "#94a3b8" }}>No sprints yet.</p>
        )}
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {sprints.map(s => {
            const { bg, text } = statusColor(s.status)
            return (
              <div
                key={s.id}
                data-testid={`sprint-row-${s.id}`}
                style={{
                  display: "flex", alignItems: "center", justifyContent: "space-between",
                  padding: "14px 16px", borderRadius: "8px",
                  border: "1px solid #e2e8f0", background: "white",
                }}
              >
                <div>
                  <span style={{ fontWeight: 600, fontSize: "15px" }}>{s.goal || `Sprint ${s.id}`}</span>
                  {s.starts_at && (
                    <span style={{ color: "#64748b", fontSize: "13px", marginLeft: "12px" }}>
                      {s.starts_at} → {s.ends_at || "?"}
                    </span>
                  )}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                  <span style={{
                    padding: "2px 10px", borderRadius: "12px",
                    background: bg, color: text,
                    fontSize: "12px", fontWeight: 600,
                    textTransform: "capitalize",
                  }}>
                    {s.status}
                  </span>
                  {s.status === "planning" && (
                    <button
                      data-testid={`activate-sprint-${s.id}`}
                      onClick={() => handlePatch(s.id, "active")}
                      style={actionBtn("#22c55e")}
                    >
                      Activate
                    </button>
                  )}
                  {s.status === "active" && (
                    <button
                      data-testid={`close-sprint-${s.id}`}
                      onClick={() => handlePatch(s.id, "closed")}
                      style={actionBtn("#64748b")}
                    >
                      Close
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </section>
    </main>
  )
}

const inputStyle: React.CSSProperties = {
  padding: "8px 12px",
  border: "1px solid #e2e8f0",
  borderRadius: "4px",
  fontSize: "14px",
  width: "100%",
  boxSizing: "border-box",
}

function actionBtn(bg: string): React.CSSProperties {
  return {
    padding: "5px 12px", borderRadius: "4px",
    background: bg, color: "white",
    border: "none", cursor: "pointer",
    fontWeight: 500, fontSize: "13px",
  }
}
