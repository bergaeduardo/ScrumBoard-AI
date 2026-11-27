"use client"
import { useDraggable } from "@dnd-kit/core"
import { CSS } from "@dnd-kit/utilities"
import type { Ticket } from "@/src/lib/api-client"

interface Props {
  ticket: Ticket
}

export function TicketCard({ ticket }: Props) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: ticket.id,
  })

  const style = transform ? { transform: CSS.Translate.toString(transform) } : undefined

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
        border: ticket.status === "blocked" ? "2px solid #ef4444" : "1px solid #e2e8f0",
        position: "relative",
        userSelect: "none",
      }}
      data-testid={`ticket-${ticket.id}`}
      {...attributes}
      {...listeners}
    >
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
