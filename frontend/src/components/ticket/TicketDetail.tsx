"use client"
import { useEffect, useRef, useState } from "react"
import type { Criterion, TicketDetail as TicketDetailType, TicketEvent } from "@/src/lib/api-client"
import { apiClient } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"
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
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    dialog.showModal()
    const handleCancel = () => onClose()
    dialog.addEventListener("cancel", handleCancel)
    return () => dialog.removeEventListener("cancel", handleCancel)
  }, [onClose])

  useEffect(() => {
    setTicket(null)
    setCriteria([])
    setEvents([])
    apiClient.getTicketDetail(ticketId).then(setTicket)
    apiClient.getCriteria(ticketId).then(setCriteria)
    apiClient.getEvents(ticketId).then(setEvents)
  }, [ticketId])

  function handleClose() {
    dialogRef.current?.close()
    onClose()
  }

  return (
    <dialog
      ref={dialogRef}
      className="detail-dialog"
      data-testid="ticket-detail-panel"
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "16px" }}>
        <span style={{ fontSize: "12px", fontWeight: 600, color: "#64748b" }}>{ticketId}</span>
        <button
          data-testid="close-detail"
          onClick={handleClose}
          aria-label={dict.ticketDetail.closeLabel}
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
        <p style={{ color: "#94a3b8" }}>{dict.ticketDetail.loading}</p>
      ) : (
        <>
          <h2
            data-testid="detail-title"
            style={{ fontSize: "16px", fontWeight: 700, margin: "0 0 16px", lineHeight: 1.4 }}
          >
            {ticket.title}
          </h2>

          <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "6px 12px", fontSize: "13px", marginBottom: "24px" }}>
            <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.status}</dt>
            <dd data-testid="detail-status" style={{ margin: 0, fontWeight: 500 }}>{ticket.status}</dd>

            <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.assignee}</dt>
            <dd data-testid="detail-assignee" style={{ margin: 0 }}>
              {ticket.assignee_id != null ? `${dict.common.agentPrefix} ${ticket.assignee_id}` : dict.common.none}
            </dd>

            <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.estimate}</dt>
            <dd data-testid="detail-estimate" style={{ margin: 0 }}>{ticket.estimate ?? dict.common.none}</dd>
          </dl>

          <section style={{ marginBottom: "24px" }}>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              {dict.ticketDetail.acceptanceCriteria}
            </h3>
            <CriteriaList criteria={criteria} />
          </section>

          <section style={{ marginBottom: "24px" }}>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              {dict.ticketDetail.eventTimeline}
            </h3>
            <EventTimeline events={events} />
          </section>

          <section>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              {dict.ticketDetail.comments}
            </h3>
            <CommentBox ticketId={ticketId} />
          </section>
        </>
      )}
    </dialog>
  )
}
