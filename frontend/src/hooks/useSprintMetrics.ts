"use client"
import { useState, useEffect, useCallback } from "react"

export interface SprintMetrics {
  id: number
  board_id: number
  goal: string | null
  starts_at: string | null
  ends_at: string | null
  status: "planned" | "active" | "closed"
  capacity_points: number
  budget_usd: number | null
  created_at: string
  active_ticket_count: number
  consumed_budget_usd: number
}

export function useSprintMetrics(sprintId: string) {
  const [metrics, setMetrics] = useState<SprintMetrics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Holds a status override received from SSE before or after initial load
  const [liveStatus, setLiveStatus] = useState<string | null>(null)

  const loadMetrics = useCallback(async () => {
    try {
      setLoading(true)
      const res = await fetch(`/api/sprints/${sprintId}`)
      if (!res.ok) throw new Error("Failed to fetch sprint metrics")
      const data: SprintMetrics = await res.json()
      setMetrics(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load sprint metrics")
    } finally {
      setLoading(false)
    }
  }, [sprintId])

  useEffect(() => {
    loadMetrics()
  }, [loadMetrics])

  useEffect(() => {
    const es = new EventSource("/api/stream")
    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (
          data.type === "sprint_status_updated" &&
          String(data.sprint_id) === String(sprintId)
        ) {
          setLiveStatus(data.status)
        }
      } catch {
        // ignore malformed events
      }
    }
    es.onerror = () => {
      // connection closed or failed; EventSource auto-reconnects
    }
    return () => es.close()
  }, [sprintId])

  const displayMetrics =
    metrics && liveStatus
      ? { ...metrics, status: liveStatus as SprintMetrics["status"] }
      : metrics

  return { metrics: displayMetrics, loading, error }
}
