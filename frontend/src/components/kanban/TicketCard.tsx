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

  // Track pointer-down position to distinguish click from drag.
  // We use onPointerUp (not onClick) because dnd-kit may call
  // preventDefault on pointerdown, which suppresses the click event.
  const pointerDownPos = useRef<{ x: number; y: number } | null>(null)

  const style = transform ? { transform: CSS.Translate.toString(transform) } : undefined

  function handlePointerDown(e: React.PointerEvent) {
    pointerDownPos.current = { x: e.clientX, y: e.clientY }
    // Forward to dnd-kit's listener
    ;(listeners as Record<string, (e: React.PointerEvent) => void>).onPointerDown?.(e)
  }

  function handlePointerUp(e: React.PointerEvent) {
    if (!pointerDownPos.current) return
    const dist = Math.hypot(
      e.clientX - pointerDownPos.current.x,
      e.clientY - pointerDownPos.current.y,
    )
    pointerDownPos.current = null
    // Only open panel if this was a tap/click, not the end of a drag
    if (dist < 8 && !isDragging) {
      onOpenDetail?.(ticket.id)
    }
  }

  return (
    <div
      ref={setNodeRef}
      style={{
        ...style,
        opacity: isDragging ? 0.5 : 1,
        cursor: "grab",
        padding: "8px 10px",
        marginBottom: "8px",
        background: "white",
        borderRadius: "6px",
        border: hasConflict ? "2px solid #f59e0b" : ticket.status === "blocked" ? "2px solid #ef4444" : "1px solid #e2e8f0",
        position: "relative",
        userSelect: "none",
      }}
      data-testid={`ticket-${ticket.id}`}
      {...attributes}
      {...listeners}
      onPointerDown={handlePointerDown}
      onPointerUp={handlePointerUp}
    >
      {hasConflict && (
        <span
          data-testid={`conflict-badge-${ticket.id}`}
          aria-label="Conflict"
          title="File conflict with another agent"
          style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            background: "#f59e0b",
            color: "white",
            borderRadius: "50%",
            width: "18px",
            height: "18px",
            fontSize: "11px",
            fontWeight: "bold",
            marginRight: "6px",
            flexShrink: 0,
          }}
        >
          ⚡
        </span>
      )}
      {ticket.status === "blocked" && (
        <span
          data-testid="blocked-badge"
          aria-label="Blocked"
          style={{
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            background: "#ef4444",
            color: "white",
            borderRadius: "50%",
            width: "18px",
            height: "18px",
            fontSize: "11px",
            fontWeight: "bold",
            marginRight: "6px",
            flexShrink: 0,
          }}
        >
          !
        </span>
      )}
      <strong style={{ fontSize: "12px", color: "#64748b" }}>{ticket.id}</strong>
      <div style={{ fontSize: "14px", marginTop: "4px" }}>{ticket.title}</div>
    </div>
  )
}
