"use client"
import { useState, useEffect } from "react"
import { apiClient, type Sprint } from "@/src/lib/api-client"

const BOARD_ID = 1

type PlanResult = {
  proposed_tickets: { ticket_id: string; title: string; estimate: string | null; points: number }[]
  total_points: number
  capacity_points: number
  unscheduled: { ticket_id: string; title: string; points: number }[]
}

type RetroReport = {
  sprint_id: number
  velocity_points: number
  rework_rate: number
  top_blockers: string[]
  ai_narrative: string
}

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
  const [planResult, setPlanResult] = useState<PlanResult | null>(null)
  const [planCapacity, setPlanCapacity] = useState("15")
  const [planning, setPlanning] = useState(false)
  const [retros, setRetros] = useState<Record<number, RetroReport>>({})
  const [loadingRetro, setLoadingRetro] = useState<number | null>(null)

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
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Failed to update sprint status"
      alert(msg)
    }
  }

  async function handlePlanSprint() {
    setPlanning(true)
    try {
      const result = await apiClient.planSprint(BOARD_ID, Number(planCapacity))
      setPlanResult(result)
    } catch {
      alert("Failed to plan sprint")
    } finally {
      setPlanning(false)
    }
  }

  async function handleRetro(sprintId: number) {
    setLoadingRetro(sprintId)
    try {
      const report = await apiClient.getSprintReport(sprintId)
      setRetros(prev => ({ ...prev, [sprintId]: report }))
    } catch {
      alert("Failed to generate retrospective")
    } finally {
      setLoadingRetro(null)
    }
  }

  if (loading) return <main className="page-main"><p>Loading…</p></main>
  if (error) return <main className="page-main"><p role="alert">{error}</p></main>

  return (
    <main className="page-main" style={{ maxWidth: "860px" }}>
      <h1 className="page-title">Sprint Management</h1>

      <section style={{ marginBottom: "var(--spacing-8)" }}>
        <h2 style={{ fontSize: "15px", fontWeight: 700, marginBottom: "var(--spacing-3)", color: "var(--color-text-secondary)", textTransform: "uppercase", letterSpacing: "0.05em" }}>Sprints</h2>
        {sprints.length === 0 && <p style={{ color: "var(--color-text-muted)" }}>No sprints yet.</p>}
        <table data-testid="sprints-table" style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ background: "var(--color-bg-subtle)", fontSize: "11.5px", textTransform: "uppercase", color: "var(--color-text-muted)", letterSpacing: "0.06em" }}>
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
                <>
                  <tr key={s.id} style={{ borderBottom: "1px solid var(--color-border)" }}>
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
                          className="btn btn-primary"
                          style={{ padding: "4px 10px", fontSize: "13px" }}
                        >
                          Activate
                        </button>
                      )}
                      {s.status === "active" && (
                        <button
                          data-testid={`close-sprint-${s.id}`}
                          onClick={() => handlePatch(s.id, "closed")}
                          className="btn btn-secondary"
                          style={{ padding: "4px 10px", fontSize: "13px" }}
                        >
                          Close
                        </button>
                      )}
                      {s.status === "closed" && (
                        <button
                          data-testid={`retro-btn-${s.id}`}
                          onClick={() => handleRetro(s.id)}
                          disabled={loadingRetro === s.id}
                          className="btn btn-secondary"
                          style={{ padding: "4px 10px", fontSize: "13px" }}
                        >
                          {loadingRetro === s.id ? "Generating…" : "Retrospective"}
                        </button>
                      )}
                    </td>
                  </tr>
                  {retros[s.id] && (
                    <tr key={`retro-${s.id}`}>
                      <td colSpan={6} style={{ padding: "12px 16px", background: "var(--color-bg-subtle)", borderBottom: "1px solid var(--color-border)" }}>
                        <div data-testid={`retro-panel-${s.id}`} style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                          <strong style={{ fontSize: "13px" }}>Sprint Retrospective</strong>
                          <div style={{ display: "flex", gap: "24px", fontSize: "13px" }}>
                            <span>Velocity: <strong>{retros[s.id].velocity_points} pts</strong></span>
                            <span>Rework rate: <strong>{(retros[s.id].rework_rate * 100).toFixed(0)}%</strong></span>
                            {retros[s.id].top_blockers.length > 0 && (
                              <span>Top blockers: <strong>{retros[s.id].top_blockers.join(", ")}</strong></span>
                            )}
                          </div>
                          <p style={{ fontSize: "13px", margin: 0 }}>{retros[s.id].ai_narrative}</p>
                        </div>
                      </td>
                    </tr>
                  )}
                </>
              )
            })}
          </tbody>
        </table>
      </section>

      <section style={{ marginBottom: "var(--spacing-8)" }}>
        <h2 style={{ fontSize: "15px", fontWeight: 700, marginBottom: "var(--spacing-3)", color: "var(--color-text-secondary)", textTransform: "uppercase", letterSpacing: "0.05em" }}>Plan Sprint</h2>
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "12px" }}>
          <label style={{ fontSize: "14px", fontWeight: 500 }}>
            Capacity (points):
            <input
              type="number"
              min={1}
              value={planCapacity}
              onChange={e => setPlanCapacity(e.target.value)}
              style={{ ...inputStyle, width: "80px", marginLeft: "8px" }}
            />
          </label>
          <button
            data-testid="plan-sprint-btn"
            onClick={handlePlanSprint}
            disabled={planning}
            style={btnPrimary}
          >
            {planning ? "Planning…" : "Plan Sprint"}
          </button>
        </div>
        {planResult && (
          <div data-testid="plan-sprint-result">
            <p style={{ fontSize: "13px", color: "#64748b", marginBottom: "8px" }}>
              Proposed: {planResult.total_points}/{planResult.capacity_points} pts
              {planResult.unscheduled.length > 0 && ` · ${planResult.unscheduled.length} unscheduled`}
            </p>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}>
              <thead>
                <tr style={{ background: "#f8fafc", color: "#64748b" }}>
                  <th style={th}>Ticket</th>
                  <th style={th}>Title</th>
                  <th style={th}>Estimate</th>
                  <th style={th}>Points</th>
                </tr>
              </thead>
              <tbody>
                {planResult.proposed_tickets.map(t => (
                  <tr key={t.ticket_id} style={{ borderBottom: "1px solid #e2e8f0" }}>
                    <td style={td}>{t.ticket_id}</td>
                    <td style={td}>{t.title}</td>
                    <td style={td}>{t.estimate ?? "—"}</td>
                    <td style={td}>{t.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h2 style={{ fontSize: "15px", fontWeight: 700, marginBottom: "var(--spacing-3)", color: "var(--color-text-secondary)", textTransform: "uppercase", letterSpacing: "0.05em" }}>Create Sprint</h2>
        <form data-testid="create-sprint-form" onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: "var(--spacing-3)", maxWidth: "400px" }}>
          {createError && <p role="alert" style={{ color: "var(--color-red-500)" }}>{createError}</p>}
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
