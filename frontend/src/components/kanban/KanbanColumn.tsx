"use client"
import { useDroppable } from "@dnd-kit/core"
import type { Ticket } from "@/src/lib/api-client"
import { TicketCard } from "./TicketCard"

const COLUMN_LABELS: Record<string, string> = {
  todo: "Todo",
  in_progress: "In Progress",
  in_review: "In Review",
  blocked: "Blocked",
  done: "Done",
}

interface Props {
  id: string
  tickets: Ticket[]
  conflictTickets?: Set<string>
  matchIds?: Set<string> | null
  onOpenDetail?: (ticketId: string) => void
}

export function KanbanColumn({ id, tickets, conflictTickets, matchIds, onOpenDetail }: Props) {
  const { setNodeRef, isOver } = useDroppable({ id })

  return (
    <div
      ref={setNodeRef}
      data-testid={`column-${id}`}
      style={{
        flex: "1 1 180px",
        minWidth: "180px",
        minHeight: "400px",
        background: isOver ? "#dbeafe" : "#f8fafc",
        borderRadius: "8px",
        padding: "12px",
        transition: "background 0.15s",
        border: "1px solid #e2e8f0",
      }}
    >
      <h3
        style={{
          margin: "0 0 12px",
          fontSize: "13px",
          fontWeight: 600,
          textTransform: "uppercase",
          letterSpacing: "0.05em",
          color: id === "blocked" ? "#ef4444" : "#475569",
        }}
      >
        {COLUMN_LABELS[id] ?? id}
        <span
          style={{
            marginLeft: "6px",
            background: "#e2e8f0",
            borderRadius: "10px",
            padding: "1px 6px",
            fontSize: "11px",
            fontWeight: 500,
          }}
        >
          {tickets.length}
        </span>
      </h3>
      {tickets.map(ticket => (
        <div
          key={ticket.id}
          data-testid={matchIds != null && !matchIds.has(ticket.id) ? `dimmed-${ticket.id}` : undefined}
          style={{ opacity: matchIds != null && !matchIds.has(ticket.id) ? 0.3 : 1, transition: "opacity 0.2s" }}
        >
          <TicketCard
            ticket={ticket}
            hasConflict={conflictTickets?.has(ticket.id) ?? false}
            onOpenDetail={onOpenDetail}
          />
        </div>
      ))}
    </div>
  )
}
