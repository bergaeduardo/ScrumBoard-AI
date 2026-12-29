import type { TicketEvent } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"

interface Props {
  events: TicketEvent[]
}

export function EventTimeline({ events }: Props) {
  if (events.length === 0) {
    return <p style={{ color: "#64748b", fontSize: "13px" }}>{dict.ticketDetail.noEvents}</p>
  }

  const sorted = [...events].sort(
    (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
  )

  return (
    <ol style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {sorted.map(e => (
        <li
          key={e.id}
          data-testid={`event-item-${e.id}`}
          style={{
            display: "flex",
            gap: "10px",
            paddingBottom: "12px",
            fontSize: "13px",
          }}
        >
          <div style={{ width: "2px", background: "#e2e8f0", flexShrink: 0, marginTop: "4px" }} />
          <div>
            <span
              data-testid={`event-type-${e.id}`}
              style={{ fontWeight: 600, color: "#334155" }}
            >
              {e.type}
            </span>
            {e.actor_id != null && (
              <span
                data-testid={`event-actor-${e.id}`}
                style={{ color: "#64748b", marginLeft: "6px" }}
              >
                by agent {e.actor_id}
              </span>
            )}
            <div style={{ color: "#94a3b8", fontSize: "11px" }}>
              {new Date(e.created_at).toLocaleString()}
            </div>
          </div>
        </li>
      ))}
    </ol>
  )
}
