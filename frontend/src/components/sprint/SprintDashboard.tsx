"use client"
import { useSprintMetrics } from "@/src/hooks/useSprintMetrics"
import { BurndownChart } from "./BurndownChart"

const STATUS_COLOR: Record<string, string> = {
  planned: "#6b7280",
  active: "#10b981",
  closed: "#ef4444",
}

interface SprintDashboardProps {
  sprintId: string
}

export function SprintDashboard({ sprintId }: SprintDashboardProps) {
  const { metrics, loading, error } = useSprintMetrics(sprintId)

  if (loading) return <p data-testid="sprint-loading">Loading sprint…</p>
  if (error) return <p role="alert">{error}</p>
  if (!metrics) return null

  const budgetPct =
    metrics.budget_usd && metrics.budget_usd > 0
      ? Math.min(100, (metrics.consumed_budget_usd / metrics.budget_usd) * 100).toFixed(0)
      : null

  return (
    <main style={{ padding: "24px", maxWidth: "900px" }}>
      <div
        style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}
      >
        <h1 style={{ fontSize: "20px", fontWeight: 700, margin: 0 }}>Sprint Dashboard</h1>
        <span
          data-testid="status-badge"
          style={{
            padding: "2px 10px",
            borderRadius: "9999px",
            fontSize: "12px",
            fontWeight: 600,
            background: STATUS_COLOR[metrics.status] ?? "#6b7280",
            color: "#fff",
          }}
        >
          {metrics.status}
        </span>
      </div>

      {metrics.goal && (
        <p
          data-testid="sprint-goal"
          style={{ marginBottom: "20px", color: "#374151", fontSize: "15px" }}
        >
          {metrics.goal}
        </p>
      )}

      <div
        style={{ display: "flex", gap: "16px", marginBottom: "28px", flexWrap: "wrap" }}
      >
        <div
          data-testid="capacity-points"
          style={{
            background: "#f3f4f6",
            padding: "14px 20px",
            borderRadius: "8px",
            minWidth: "160px",
          }}
        >
          <div style={{ fontSize: "11px", color: "#6b7280", fontWeight: 600, marginBottom: "4px" }}>
            CAPACITY
          </div>
          <div style={{ fontSize: "22px", fontWeight: 700 }}>
            {metrics.active_ticket_count} / {metrics.capacity_points} pts
          </div>
        </div>

        <div
          data-testid="budget-consumed"
          style={{
            background: "#f3f4f6",
            padding: "14px 20px",
            borderRadius: "8px",
            minWidth: "160px",
          }}
        >
          <div style={{ fontSize: "11px", color: "#6b7280", fontWeight: 600, marginBottom: "4px" }}>
            BUDGET
          </div>
          <div style={{ fontSize: "22px", fontWeight: 700 }}>
            ${metrics.consumed_budget_usd.toFixed(2)}
            {metrics.budget_usd != null ? ` / $${metrics.budget_usd}` : ""}
          </div>
          {budgetPct && (
            <div style={{ fontSize: "12px", color: "#6b7280", marginTop: "2px" }}>
              {budgetPct}% consumed
            </div>
          )}
        </div>
      </div>

      {metrics.starts_at && metrics.ends_at && (
        <section>
          <h2 style={{ fontSize: "15px", fontWeight: 600, marginBottom: "12px" }}>Burndown</h2>
          <BurndownChart
            startsAt={metrics.starts_at}
            endsAt={metrics.ends_at}
            capacityPoints={metrics.capacity_points}
          />
        </section>
      )}
    </main>
  )
}
