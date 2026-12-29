"use client"
import { useDroppable } from "@dnd-kit/core"
import type { Ticket } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"
import { TicketCard } from "./TicketCard"

const COLUMN_LABELS: Record<string, string> = dict.status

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
      className="kanban-col"
      data-testid={`column-${id}`}
      data-state={id}
      data-over={isOver ? "true" : undefined}
    >
      <header className="kanban-col-header">
        <h3 className="kanban-col-title">{COLUMN_LABELS[id] ?? id}</h3>
        <span className="kanban-col-count">{tickets.length}</span>
      </header>

      {tickets.length === 0 && (
        <p className="kanban-col-empty" data-testid={`column-empty-${id}`}>
          {dict.kanban.emptyColumn}
        </p>
      )}

      {tickets.map(ticket => (
        <div
          key={ticket.id}
          data-testid={matchIds != null && !matchIds.has(ticket.id) ? `dimmed-${ticket.id}` : undefined}
          style={{
            opacity: matchIds != null && !matchIds.has(ticket.id) ? 0.3 : 1,
            transition: `opacity 200ms ease`,
          }}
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
