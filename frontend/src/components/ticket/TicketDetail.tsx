"use client"
import { useEffect, useState } from "react"
import type { Criterion, TicketDetail as TicketDetailType, TicketEvent } from "@/src/lib/api-client"
import { apiClient } from "@/src/lib/api-client"
import { CriteriaList } from "./CriteriaList"
import { CommentBox } from "./CommentBox"
import { EventTimeline } from "./EventTimeline"

interface Props {
  ticketId: string
  onClose: () => void
}

export function TicketDetail({ ticketId, onClose }: Props) {
  const [ticket, setTicket] = useState<TicketDetailType | null>(null)
  const [criteria, setCriteria] = useState<Criterion[]>([])
  const [events, setEvents] = useState<TicketEvent[]>([])

  useEffect(() => {
    setTicket(null)
    setCriteria([])
    setEvents([])
    apiClient.getTicketDetail(ticketId).then(setTicket)
    apiClient.getCriteria(ticketId).then(setCriteria)
    apiClient.getEvents(ticketId).then(setEvents)
  }, [ticketId])

  return (
    <div
      data-testid="ticket-detail-panel"
      style={{
        position: "fixed",
        right: 0,
        top: 0,
        width: "440px",
        height: "100vh",
        background: "white",
        borderLeft: "1px solid #e2e8f0",
        overflowY: "auto",
        padding: "24px",
        zIndex: 100,
        boxShadow: "-4px 0 20px rgba(0,0,0,0.08)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "16px" }}>
        <span style={{ fontSize: "12px", fontWeight: 600, color: "#64748b" }}>{ticketId}</span>
        <button
          data-testid="close-detail"
          onClick={onClose}
          aria-label="Close detail panel"
          style={{
            background: "none",
            border: "none",
            cursor: "pointer",
            fontSize: "18px",
            color: "#64748b",
            lineHeight: 1,
            padding: "0 4px",
          }}
        >
          ✕
        </button>
      </div>

      {!ticket ? (
        <p style={{ color: "#94a3b8" }}>Loading…</p>
      ) : (
        <>
          <h2
            data-testid="detail-title"
            style={{ fontSize: "16px", fontWeight: 700, margin: "0 0 16px", lineHeight: 1.4 }}
          >
            {ticket.title}
          </h2>

          <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "6px 12px", fontSize: "13px", marginBottom: "24px" }}>
            <dt style={{ color: "#64748b", fontWeight: 500 }}>Status</dt>
            <dd data-testid="detail-status" style={{ margin: 0, fontWeight: 500 }}>{ticket.status}</dd>

            <dt style={{ color: "#64748b", fontWeight: 500 }}>Assignee</dt>
            <dd data-testid="detail-assignee" style={{ margin: 0 }}>
              {ticket.assignee_id != null ? `Agent ${ticket.assignee_id}` : "—"}
            </dd>

            <dt style={{ color: "#64748b", fontWeight: 500 }}>Estimate</dt>
            <dd data-testid="detail-estimate" style={{ margin: 0 }}>{ticket.estimate ?? "—"}</dd>
          </dl>

          <section style={{ marginBottom: "24px" }}>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              Acceptance Criteria
            </h3>
            <CriteriaList criteria={criteria} />
          </section>

          <section style={{ marginBottom: "24px" }}>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              Event Timeline
            </h3>
            <EventTimeline events={events} />
          </section>

          <section>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              Comments
            </h3>
            <CommentBox ticketId={ticketId} />
          </section>
        </>
      )}
    </div>
  )
}
