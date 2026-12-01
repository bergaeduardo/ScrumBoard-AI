"use client"
import { useRef } from "react"
import { useDraggable } from "@dnd-kit/core"
import { CSS } from "@dnd-kit/utilities"
import type { Ticket } from "@/src/lib/api-client"

interface Props {
  ticket: Ticket
  hasConflict?: boolean
  onOpenDetail?: (ticketId: string) => void
}

export function TicketCard({ ticket, hasConflict, onOpenDetail }: Props) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: ticket.id,
  })

  const pointerDownPos = useRef<{ x: number; y: number } | null>(null)

  const style = transform ? { transform: CSS.Translate.toString(transform) } : undefined

  function handlePointerDown(e: React.PointerEvent) {
    pointerDownPos.current = { x: e.clientX, y: e.clientY }
    ;(listeners as Record<string, (e: React.PointerEvent) => void>).onPointerDown?.(e)
  }

  function handlePointerUp(e: React.PointerEvent) {
    if (!pointerDownPos.current) return
    const dist = Math.hypot(
      e.clientX - pointerDownPos.current.x,
      e.clientY - pointerDownPos.current.y,
    )
    pointerDownPos.current = null
    if (dist < 8 && !isDragging) {
      onOpenDetail?.(ticket.id)
    }
  }

  return (
    <article
      ref={setNodeRef}
      style={style}
      className="ticket-card"
      data-testid={`ticket-${ticket.id}`}
      data-dragging={isDragging ? "true" : undefined}
      data-conflict={hasConflict ? "true" : undefined}
      data-blocked={ticket.status === "blocked" ? "true" : undefined}
      {...attributes}
      {...listeners}
      onPointerDown={handlePointerDown}
      onPointerUp={handlePointerUp}
    >
      <div className="ticket-card-meta">
        <span className="ticket-id">{ticket.id}</span>
        {ticket.type && (
          <span className="ticket-chip" data-type={ticket.type}>
            {ticket.type}
          </span>
        )}
        {hasConflict && (
          <span
            className="ticket-badge ticket-badge-conflict"
            data-testid={`conflict-badge-${ticket.id}`}
            aria-label="Conflict"
            title="File conflict with another agent"
          >
            ⚡
          </span>
        )}
        {ticket.status === "blocked" && !hasConflict && (
          <span
            className="ticket-badge ticket-badge-blocked"
            data-testid="blocked-badge"
            aria-label="Blocked"
          >
            !
          </span>
        )}
        {(ticket as { estimate?: string | null }).estimate && (
          <span className="ticket-estimate" title="Story points">
            {(ticket as { estimate?: string | null }).estimate}
          </span>
        )}
      </div>
      <p className="ticket-title">{ticket.title}</p>
    </article>
  )
}
