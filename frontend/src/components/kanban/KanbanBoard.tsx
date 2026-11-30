"use client"
import { useState, useEffect } from "react"
import {
  DndContext,
  type DragEndEvent,
  closestCorners,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core"
import { useTickets } from "@/src/hooks/useTickets"
import { useBoardEvents } from "@/src/hooks/useBoardEvents"
import { apiClient } from "@/src/lib/api-client"
import { KanbanColumn } from "./KanbanColumn"
import { TicketDetail } from "@/src/components/ticket/TicketDetail"

const COLUMNS = ["todo", "in_progress", "in_review", "blocked", "done"] as const

export function KanbanBoard({ boardId = 1 }: { boardId?: number }) {
  const [selectedSprint, setSelectedSprint] = useState<number | "">("")
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null)
  const [lastCompleted, setLastCompleted] = useState<string | null>(null)
  const [conflictTickets, setConflictTickets] = useState<Set<string>>(new Set())
  const { tickets, loading, error, updateTicketStatus } = useTickets()
  const { events } = useBoardEvents(boardId)

  // Apply real-time SSE events
  useEffect(() => {
    const last = events[events.length - 1]
    if (!last) return
    if (last.event_type === "ticket_claimed" && last.ticket_id) {
      updateTicketStatus(last.ticket_id, "in_progress")
    } else if (last.event_type === "ticket_conflict" && last.ticket_id) {
      setConflictTickets(prev => new Set([...prev, last.ticket_id as string]))
    }
  }, [events, updateTicketStatus])

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: { distance: 8 },
    }),
  )

  const sprintIds = [...new Set(
    tickets.map(t => t.sprint_id).filter((id): id is number => id !== null)
  )].sort((a, b) => a - b)

  const visible = selectedSprint !== ""
    ? tickets.filter(t => t.sprint_id === selectedSprint)
    : tickets

  async function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event
    if (!over) return
    const ticketId = active.id as string
    const newStatus = over.id as string
    const ticket = tickets.find(t => t.id === ticketId)
    if (!ticket || ticket.status === newStatus) return

    updateTicketStatus(ticketId, newStatus)
    if (newStatus === "done") setLastCompleted(ticketId)
    try {
      await apiClient.transitionTicket(ticketId, newStatus)
    } catch {
      updateTicketStatus(ticketId, ticket.status)
      if (newStatus === "done") setLastCompleted(null)
    }
  }

  if (loading) return <p data-testid="board-loading">Loading…</p>
  if (error) return <p role="alert">{error}</p>

  return (
    <div>
      <div style={{ marginBottom: "16px", display: "flex", alignItems: "center", gap: "8px" }}>
        <label htmlFor="sprint-filter" style={{ fontSize: "14px", fontWeight: 500 }}>
          Sprint:
        </label>
        <select
          id="sprint-filter"
          data-testid="sprint-filter"
          value={selectedSprint}
          onChange={e => setSelectedSprint(e.target.value ? Number(e.target.value) : "")}
          style={{ padding: "4px 8px", borderRadius: "4px", border: "1px solid #e2e8f0" }}
        >
          <option value="">All sprints</option>
          {sprintIds.map(id => (
            <option key={id} value={id}>
              Sprint {id}
            </option>
          ))}
        </select>
      </div>

      <DndContext sensors={sensors} onDragEnd={handleDragEnd} collisionDetection={closestCorners}>
        <div style={{ display: "flex", gap: "12px", overflowX: "auto" }}>
          {COLUMNS.map(col => (
            <KanbanColumn
              key={col}
              id={col}
              tickets={visible.filter(t => t.status === col)}
              conflictTickets={conflictTickets}
              onOpenDetail={setSelectedTicketId}
            />
          ))}
        </div>
      </DndContext>

      {selectedTicketId && (
        <TicketDetail
          ticketId={selectedTicketId}
          onClose={() => setSelectedTicketId(null)}
        />
      )}

      {lastCompleted && (
        <div
          data-testid="completion-badge"
          role="status"
          aria-label={`Ticket ${lastCompleted} completed`}
          onClick={() => setLastCompleted(null)}
          style={{
            position: "fixed",
            top: "20px",
            right: "20px",
            background: "#10b981",
            color: "white",
            padding: "12px 20px",
            borderRadius: "8px",
            fontWeight: 600,
            zIndex: 1000,
            cursor: "pointer",
            boxShadow: "0 4px 12px rgba(16,185,129,0.4)",
          }}
        >
          🎉 {lastCompleted} done!
        </div>
      )}
    </div>
  )
}
