"use client"
import { useState } from "react"
import {
  DndContext,
  type DragEndEvent,
  closestCorners,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core"
import { useTickets } from "@/src/hooks/useTickets"
import { apiClient } from "@/src/lib/api-client"
import { KanbanColumn } from "./KanbanColumn"
import { TicketDetail } from "@/src/components/ticket/TicketDetail"

const COLUMNS = ["todo", "in_progress", "in_review", "blocked", "done"] as const

export function KanbanBoard() {
  const [selectedSprint, setSelectedSprint] = useState<number | "">("")
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null)
  const { tickets, loading, error, updateTicketStatus } = useTickets()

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
    try {
      await apiClient.transitionTicket(ticketId, newStatus)
    } catch {
      updateTicketStatus(ticketId, ticket.status)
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
    </div>
  )
}
