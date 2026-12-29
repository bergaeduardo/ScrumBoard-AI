"use client"
import { useEffect, useRef, useState } from "react"
import type { Agent, Criterion, TicketDetail as TicketDetailType, TicketEvent } from "@/src/lib/api-client"
import { apiClient } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"
import { CriteriaList } from "./CriteriaList"
import { CommentBox } from "./CommentBox"
import { EventTimeline } from "./EventTimeline"

interface Props {
  ticketId: string
  onClose: () => void
}

const TERMINAL_STATUSES = new Set(["done", "cancelled"])
const CRITERIA_EDITABLE_STATUSES = new Set(["todo", "in_progress"])

const STATUS_REASON_KEYS: Record<string, keyof typeof dict.ticketDetail> = {
  in_review: "statusReasonInReview",
  approved: "statusReasonApproved",
  blocked: "statusReasonBlocked",
  done: "statusReasonDone",
  cancelled: "statusReasonCancelled",
}

export function TicketDetail({ ticketId, onClose }: Props) {
  const [ticket, setTicket] = useState<TicketDetailType | null>(null)
  const [criteria, setCriteria] = useState<Criterion[]>([])
  const [events, setEvents] = useState<TicketEvent[]>([])
  const [agents, setAgents] = useState<Agent[]>([])
  const dialogRef = useRef<HTMLDialogElement>(null)

  const [estimateInput, setEstimateInput] = useState("")
  const [assigneeInput, setAssigneeInput] = useState("")
  const [savingFields, setSavingFields] = useState(false)
  const [fieldsErr, setFieldsErr] = useState<string | null>(null)

  const [actionPending, setActionPending] = useState<"unblock" | "cancel" | null>(null)
  const [actionErr, setActionErr] = useState<string | null>(null)

  const [newCritDesc, setNewCritDesc] = useState("")
  const [newCritRunner, setNewCritRunner] = useState("")
  const [newCritTarget, setNewCritTarget] = useState("")
  const [addingCriterion, setAddingCriterion] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    dialog.showModal()
    const handleCancel = () => onClose()
    dialog.addEventListener("cancel", handleCancel)
    return () => dialog.removeEventListener("cancel", handleCancel)
  }, [onClose])

  useEffect(() => {
    apiClient.getAgents().then(setAgents).catch(() => {/* non-critical */})
  }, [])

  useEffect(() => {
    setTicket(null)
    setCriteria([])
    setEvents([])
    apiClient.getTicketDetail(ticketId).then(t => {
      setTicket(t)
      setEstimateInput(t.estimate ?? "")
      setAssigneeInput(t.assignee_id != null ? String(t.assignee_id) : "")
    })
    apiClient.getCriteria(ticketId).then(setCriteria)
    apiClient.getEvents(ticketId).then(setEvents)
  }, [ticketId])

  function handleClose() {
    dialogRef.current?.close()
    onClose()
  }

  async function handleSaveFields(e: React.FormEvent) {
    e.preventDefault()
    setSavingFields(true)
    setFieldsErr(null)
    try {
      const updated = await apiClient.editTicket(ticketId, {
        estimate: estimateInput.trim() || null,
        assignee_id: assigneeInput.trim() ? Number(assigneeInput.trim()) : null,
      })
      setTicket(updated)
    } catch {
      setFieldsErr(dict.ticketDetail.saveFailed)
    } finally {
      setSavingFields(false)
    }
  }

  async function handleUnblock() {
    setActionPending("unblock")
    setActionErr(null)
    try {
      const updated = await apiClient.transitionTicket(ticketId, "todo")
      setTicket(updated)
    } catch {
      setActionErr(dict.ticketDetail.actionFailed)
    } finally {
      setActionPending(null)
    }
  }

  async function handleCancelTicket() {
    setActionPending("cancel")
    setActionErr(null)
    try {
      const updated = await apiClient.transitionTicket(ticketId, "cancelled")
      setTicket(updated)
    } catch {
      setActionErr(dict.ticketDetail.actionFailed)
    } finally {
      setActionPending(null)
    }
  }

  async function handleAddCriterion(e: React.FormEvent) {
    e.preventDefault()
    if (!newCritDesc.trim() || !newCritRunner.trim() || !newCritTarget.trim()) return
    setAddingCriterion(true)
    try {
      const created = await apiClient.createCriterion(ticketId, {
        description: newCritDesc.trim(),
        runner: newCritRunner.trim(),
        target: newCritTarget.trim(),
      })
      setCriteria(prev => [...prev, created])
      setNewCritDesc("")
      setNewCritRunner("")
      setNewCritTarget("")
    } finally {
      setAddingCriterion(false)
    }
  }

  const isTerminal = ticket ? TERMINAL_STATUSES.has(ticket.status) : true
  const criteriaEditable = ticket ? CRITERIA_EDITABLE_STATUSES.has(ticket.status) : false
  const canUnblock = ticket?.status === "blocked"
  const canCancel = ticket ? !isTerminal : false
  const statusReasonKey = ticket ? STATUS_REASON_KEYS[ticket.status] : undefined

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

          <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "6px 12px", fontSize: "13px", marginBottom: "12px" }}>
            <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.status}</dt>
            <dd data-testid="detail-status" style={{ margin: 0, fontWeight: 500 }}>
              {ticket.status}
              {statusReasonKey && (
                <div data-testid="detail-status-reason" style={{ fontWeight: 400, color: "#94a3b8", fontSize: "12px" }}>
                  {dict.ticketDetail[statusReasonKey]}
                </div>
              )}
            </dd>
          </dl>

          <form onSubmit={handleSaveFields} style={{ marginBottom: "16px" }}>
            <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "8px 12px", fontSize: "13px", alignItems: "center" }}>
              <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.assignee}</dt>
              <dd style={{ margin: 0 }}>
                <select
                  className="form-select"
                  data-testid="detail-assignee-select"
                  aria-label={dict.ticketDetail.assignee}
                  value={assigneeInput}
                  onChange={e => setAssigneeInput(e.target.value)}
                  disabled={isTerminal}
                  style={{ padding: "4px 8px", fontSize: "13px" }}
                >
                  <option value="">{dict.common.none}</option>
                  {agents.map(a => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </dd>

              <dt style={{ color: "#64748b", fontWeight: 500 }}>{dict.ticketDetail.estimate}</dt>
              <dd style={{ margin: 0 }}>
                <input
                  className="form-input"
                  data-testid="detail-estimate-input"
                  aria-label={dict.ticketDetail.estimate}
                  value={estimateInput}
                  onChange={e => setEstimateInput(e.target.value)}
                  placeholder={dict.ticketDetail.editEstimatePlaceholder}
                  disabled={isTerminal}
                  style={{ padding: "4px 8px", fontSize: "13px" }}
                />
              </dd>
            </dl>

            {fieldsErr && <p role="alert" style={{ color: "var(--color-red-500)", fontSize: "12px", marginTop: "6px" }}>{fieldsErr}</p>}

            <div style={{ display: "flex", gap: "8px", marginTop: "10px", flexWrap: "wrap" }}>
              <button
                type="submit"
                className="btn btn-secondary"
                data-testid="save-fields-btn"
                disabled={isTerminal || savingFields}
                style={{ padding: "4px 10px", fontSize: "12.5px" }}
              >
                {savingFields ? dict.ticketDetail.saving : dict.ticketDetail.save}
              </button>

              {canUnblock && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  data-testid="unblock-btn"
                  disabled={actionPending !== null}
                  onClick={handleUnblock}
                  style={{ padding: "4px 10px", fontSize: "12.5px" }}
                >
                  {actionPending === "unblock" ? dict.ticketDetail.unblocking : dict.ticketDetail.unblock}
                </button>
              )}

              {canCancel && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  data-testid="cancel-ticket-btn"
                  disabled={actionPending !== null}
                  onClick={handleCancelTicket}
                  style={{ padding: "4px 10px", fontSize: "12.5px", color: "var(--color-red-700)" }}
                >
                  {actionPending === "cancel" ? dict.ticketDetail.cancelling : dict.ticketDetail.cancelTicket}
                </button>
              )}
            </div>

            {actionErr && <p role="alert" style={{ color: "var(--color-red-500)", fontSize: "12px", marginTop: "6px" }}>{actionErr}</p>}
          </form>

          <section style={{ marginBottom: "24px" }}>
            <h3 style={{ fontSize: "13px", fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.05em", color: "#475569", marginBottom: "10px" }}>
              {dict.ticketDetail.acceptanceCriteria}
            </h3>
            <CriteriaList criteria={criteria} />

            {!criteriaEditable && (
              <p style={{ fontSize: "11.5px", color: "#94a3b8", marginTop: "8px" }}>{dict.ticketDetail.criteriaFrozenNote}</p>
            )}

            <form
              onSubmit={handleAddCriterion}
              data-testid="new-criterion-form"
              style={{ display: "flex", flexDirection: "column", gap: "6px", marginTop: "10px" }}
            >
              <input
                className="form-input"
                data-testid="new-criterion-description"
                aria-label={dict.ticketDetail.criterionDescriptionPlaceholder}
                value={newCritDesc}
                onChange={e => setNewCritDesc(e.target.value)}
                placeholder={dict.ticketDetail.criterionDescriptionPlaceholder}
                disabled={!criteriaEditable}
                style={{ padding: "4px 8px", fontSize: "12.5px" }}
              />
              <div style={{ display: "flex", gap: "6px" }}>
                <input
                  className="form-input"
                  data-testid="new-criterion-runner"
                  aria-label={dict.ticketDetail.criterionRunnerPlaceholder}
                  value={newCritRunner}
                  onChange={e => setNewCritRunner(e.target.value)}
                  placeholder={dict.ticketDetail.criterionRunnerPlaceholder}
                  disabled={!criteriaEditable}
                  style={{ padding: "4px 8px", fontSize: "12.5px", flex: 1 }}
                />
                <input
                  className="form-input"
                  data-testid="new-criterion-target"
                  aria-label={dict.ticketDetail.criterionTargetPlaceholder}
                  value={newCritTarget}
                  onChange={e => setNewCritTarget(e.target.value)}
                  placeholder={dict.ticketDetail.criterionTargetPlaceholder}
                  disabled={!criteriaEditable}
                  style={{ padding: "4px 8px", fontSize: "12.5px", flex: 1 }}
                />
              </div>
              <button
                type="submit"
                className="btn btn-secondary"
                data-testid="add-criterion-btn"
                disabled={!criteriaEditable || addingCriterion}
                style={{ padding: "4px 10px", fontSize: "12.5px", alignSelf: "flex-start" }}
              >
                {addingCriterion ? dict.ticketDetail.addingCriterion : dict.ticketDetail.addCriterion}
              </button>
            </form>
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
