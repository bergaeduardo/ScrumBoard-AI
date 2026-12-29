"use client"
import { useState, useEffect, useRef, useCallback } from "react"
import {
  DndContext,
  type DragEndEvent,
  closestCorners,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core"
import { useTickets } from "@/src/hooks/useTickets"
import { useBoardEvents } from "@/src/hooks/useBoardEvents"
import { useToasts } from "@/src/hooks/useToasts"
import { apiClient, type CreateTicketPayload } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"
import { KanbanColumn } from "./KanbanColumn"
import { TicketDetail } from "@/src/components/ticket/TicketDetail"
import { ToastContainer } from "@/src/components/notifications/ToastContainer"
import { NotificationBell } from "@/src/components/notifications/NotificationBell"
import { useNotifications } from "@/src/hooks/useNotifications"

const COLUMNS = ["todo", "in_progress", "in_review", "blocked", "done"] as const
const TICKET_TYPES = ["story", "bug", "task", "spike"] as const
const PRIORITIES = [
  { value: "low", labelKey: "priorityLow" },
  { value: "medium", labelKey: "priorityMedium" },
  { value: "high", labelKey: "priorityHigh" },
  { value: "urgent", labelKey: "priorityUrgent" },
] as const

function NewTicketModal({ onClose, onCreated, boardId }: {
  onClose: () => void
  onCreated: (ticket: CreateTicketPayload) => void
  boardId: number
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [title, setTitle] = useState("")
  const [body, setBody] = useState("")
  const [type, setType] = useState<string>("story")
  const [estimate, setEstimate] = useState("")
  const [priority, setPriority] = useState<string>("medium")
  const [sprintId, setSprintId] = useState<string>("")
  const [sprints, setSprints] = useState<{ id: number; goal: string | null }[]>([])
  const [newSprintName, setNewSprintName] = useState("")
  const [newSprintStart, setNewSprintStart] = useState("")
  const [newSprintEnd, setNewSprintEnd] = useState("")
  const [submitting, setSubmitting] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    dialog.showModal()
    const handleCancel = () => onClose()
    dialog.addEventListener("cancel", handleCancel)
    return () => dialog.removeEventListener("cancel", handleCancel)
  }, [onClose])

  useEffect(() => {
    apiClient.getSprints(boardId)
      .then(data => setSprints(data))
      .catch(() => {/* non-critical */})
  }, [boardId])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!title.trim()) return
    setSubmitting(true)
    setErr(null)
    const id = `SCRUM-${Date.now().toString(36).toUpperCase()}`
    try {
      let resolvedSprintId: number | null = sprintId ? Number(sprintId) : null
      if (sprintId === "__new__") {
        if (!newSprintName.trim()) {
          setErr(dict.newTicketModal.newSprintNameRequired)
          setSubmitting(false)
          return
        }
        const createdSprint = await apiClient.createSprint(boardId, {
          name: newSprintName.trim(),
          start_date: newSprintStart || null,
          end_date: newSprintEnd || null,
        })
        resolvedSprintId = createdSprint.id
      }
      const payload: CreateTicketPayload = {
        id,
        type,
        title: title.trim(),
        body: body.trim() || null,
        estimate: estimate || null,
        priority,
        sprint_id: resolvedSprintId,
        board_id: boardId,
      }
      await apiClient.createTicket(payload)
      onCreated({ ...payload, id })
      dialogRef.current?.close()
      onClose()
    } catch {
      setErr(dict.newTicketModal.error)
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="modal"
      data-testid="new-ticket-overlay"
    >
      <form data-testid="new-ticket-modal" onSubmit={handleSubmit}>
        <h2>{dict.newTicketModal.heading}</h2>

        {err && <p role="alert" style={{ color: "var(--color-red-500)", marginBottom: "var(--spacing-3)" }}>{err}</p>}

        <label className="form-group">
          <span className="form-label">{dict.newTicketModal.titleLabel}</span>
          <input
            className="form-input"
            data-testid="ticket-title-input"
            value={title}
            onChange={e => setTitle(e.target.value)}
            required
            autoFocus
          />
        </label>

        <label className="form-group">
          <span className="form-label">{dict.newTicketModal.descriptionLabel}</span>
          <textarea
            className="form-input"
            data-testid="ticket-description-input"
            value={body}
            onChange={e => setBody(e.target.value)}
            rows={3}
          />
        </label>

        <label className="form-group">
          <span className="form-label">{dict.newTicketModal.typeLabel}</span>
          <select
            className="form-select"
            data-testid="ticket-type-select"
            value={type}
            onChange={e => setType(e.target.value)}
          >
            {TICKET_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>

        <label className="form-group">
          <span className="form-label">{dict.newTicketModal.sprintLabel}</span>
          <select
            className="form-select"
            data-testid="ticket-sprint-select"
            value={sprintId}
            onChange={e => setSprintId(e.target.value)}
          >
            <option value="">{dict.newTicketModal.noSprint}</option>
            {sprints.map(s => (
              <option key={s.id} value={s.id}>
                {s.goal ?? `${dict.kanban.sprintLabel} ${s.id}`}
              </option>
            ))}
            <option value="__new__">{dict.newTicketModal.createNewSprint}</option>
          </select>
        </label>

        {sprintId === "__new__" && (
          <div data-testid="inline-sprint-fields" style={{ display: "flex", flexDirection: "column", gap: "var(--spacing-2)", marginBottom: "var(--spacing-4)", padding: "var(--spacing-3)", border: "1px solid var(--color-border)", borderRadius: "var(--radius-sm)" }}>
            <label className="form-group" style={{ margin: 0 }}>
              <span className="form-label">{dict.newTicketModal.newSprintNameLabel}</span>
              <input
                className="form-input"
                data-testid="new-sprint-name-input"
                value={newSprintName}
                onChange={e => setNewSprintName(e.target.value)}
              />
            </label>
            <label className="form-group" style={{ margin: 0 }}>
              <span className="form-label">{dict.newTicketModal.newSprintStartLabel}</span>
              <input
                className="form-input"
                type="date"
                data-testid="new-sprint-start-input"
                value={newSprintStart}
                onChange={e => setNewSprintStart(e.target.value)}
              />
            </label>
            <label className="form-group" style={{ margin: 0 }}>
              <span className="form-label">{dict.newTicketModal.newSprintEndLabel}</span>
              <input
                className="form-input"
                type="date"
                data-testid="new-sprint-end-input"
                value={newSprintEnd}
                onChange={e => setNewSprintEnd(e.target.value)}
              />
            </label>
          </div>
        )}

        <label className="form-group">
          <span className="form-label">{dict.newTicketModal.estimateLabel}</span>
          <input
            className="form-input"
            data-testid="ticket-estimate-input"
            value={estimate}
            onChange={e => setEstimate(e.target.value)}
            placeholder={dict.newTicketModal.estimatePlaceholder}
          />
        </label>

        <fieldset className="form-group" style={{ border: "none", padding: 0, margin: "0 0 var(--spacing-4)" }}>
          <legend className="form-label" style={{ marginBottom: "var(--spacing-1)" }}>
            {dict.newTicketModal.priorityLabel}
          </legend>
          <div style={{ display: "flex", gap: "var(--spacing-3)", flexWrap: "wrap" }}>
            {PRIORITIES.map(({ value, labelKey }) => (
              <label key={value} style={{ display: "flex", alignItems: "center", gap: "4px", fontSize: "13.5px" }}>
                <input
                  type="radio"
                  name="ticket-priority"
                  data-testid={`ticket-priority-${value}`}
                  value={value}
                  checked={priority === value}
                  onChange={() => setPriority(value)}
                />
                {dict.newTicketModal[labelKey]}
              </label>
            ))}
          </div>
        </fieldset>

        <div style={{ display: "flex", gap: "var(--spacing-2)", justifyContent: "flex-end", marginTop: "var(--spacing-2)" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => { dialogRef.current?.close(); onClose() }}
          >
            {dict.newTicketModal.cancel}
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            data-testid="submit-ticket-btn"
            disabled={submitting}
          >
            {submitting ? dict.newTicketModal.creating : dict.newTicketModal.create}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export function KanbanBoard({ boardId = 1 }: { boardId?: number }) {
  const [selectedSprint, setSelectedSprint] = useState<number | "">("")
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null)
  const [lastCompleted, setLastCompleted] = useState<string | null>(null)
  const [conflictTickets, setConflictTickets] = useState<Set<string>>(new Set())
  const [showNewTicket, setShowNewTicket] = useState(false)
  const [searchQuery, setSearchQuery] = useState("")
  const [matchIds, setMatchIds] = useState<Set<string> | null>(null)
  const searchRef = useRef<AbortController | null>(null)
  const { tickets, loading, error, updateTicketStatus, addTicket } = useTickets()
  const { events } = useBoardEvents(boardId)
  const { toasts, addToast, dismiss } = useToasts()
  const { notifications, addNotification, markAllRead, unreadCount } = useNotifications()

  useEffect(() => {
    if (!searchQuery.trim()) { setMatchIds(null); return }
    if (searchRef.current) searchRef.current.abort()
    const controller = new AbortController()
    searchRef.current = controller
    apiClient.searchTickets(searchQuery, 10)
      .then(results => {
        if (!controller.signal.aborted) {
          setMatchIds(new Set(results.map(r => r.id)))
        }
      })
      .catch(() => {/* ignore abort */})
  }, [searchQuery])

  useEffect(() => {
    const last = events[events.length - 1]
    if (!last || !last.event_type) return
    if (last.event_type === "ticket_claimed" && last.ticket_id) {
      updateTicketStatus(last.ticket_id, "in_progress")
      addToast(`Ticket ${last.ticket_id} claimed`, "info")
    } else if (last.event_type === "ticket_conflict" && last.ticket_id) {
      setConflictTickets(prev => new Set([...prev, last.ticket_id as string]))
      addToast(`Conflict on ${last.ticket_id}`, "warning")
    } else if (last.event_type === "ticket_completed" && last.ticket_id) {
      addToast(`Ticket ${last.ticket_id} completed`, "success")
    }
    addNotification(last)
  }, [events, updateTicketStatus, addToast, addNotification])

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
  )

  const sprintIds = [...new Set(
    tickets.map(t => t.sprint_id).filter((id): id is number => id !== null)
  )].sort((a, b) => a - b)

  const visible = selectedSprint !== ""
    ? tickets.filter(t => t.sprint_id === selectedSprint)
    : tickets

  const handleOpenDetail = useCallback((id: string) => setSelectedTicketId(id), [])

  async function handleDragEnd(event: DragEndEvent) {
    const { active, over } = event
    if (!over) return
    const ticketId = active.id as string
    const newStatus = over.id as string
    const ticket = tickets.find(t => t.id === ticketId)
    if (!ticket || ticket.status === newStatus) return
    updateTicketStatus(ticketId, newStatus)
    if (newStatus === "done") setLastCompleted(ticketId)
    try {
      await apiClient.transitionTicket(ticketId, newStatus)
    } catch {
      updateTicketStatus(ticketId, ticket.status)
      if (newStatus === "done") setLastCompleted(null)
    }
  }

  if (loading) return <p data-testid="board-loading">{dict.common.loading}</p>
  if (error) return <p role="alert">{error}</p>

  return (
    <div>
      <div className="board-toolbar">
        <div className="board-toolbar-left">
          <label htmlFor="sprint-filter" style={{ fontSize: "13.5px", fontWeight: 600, color: "var(--color-text-secondary)" }}>
            {dict.kanban.sprintLabel}
          </label>
          <select
            id="sprint-filter"
            data-testid="sprint-filter"
            value={selectedSprint}
            onChange={e => setSelectedSprint(e.target.value ? Number(e.target.value) : "")}
            className="form-select"
            style={{ width: "auto", padding: "5px 10px" }}
          >
            <option value="">{dict.kanban.allSprints}</option>
            {sprintIds.map(id => (
              <option key={id} value={id}>{dict.kanban.sprintLabel} {id}</option>
            ))}
          </select>

          <div className="search-wrap">
            <input
              data-testid="search-input"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              placeholder={dict.kanban.searchPlaceholder}
              className="form-input"
              style={{ width: "200px", padding: "5px 10px" }}
            />
            {searchQuery && (
              <button
                data-testid="search-clear"
                className="btn btn-secondary"
                style={{ padding: "5px 10px" }}
                onClick={() => { setSearchQuery(""); setMatchIds(null) }}
              >
                ✕
              </button>
            )}
            <button
              data-testid="new-ticket-btn"
              className="btn btn-primary"
              onClick={() => setShowNewTicket(true)}
            >
              {dict.kanban.newTicket}
            </button>
          </div>
        </div>

        <NotificationBell
          notifications={notifications}
          unreadCount={unreadCount}
          onMarkAllRead={markAllRead}
        />
      </div>

      <DndContext sensors={sensors} onDragEnd={handleDragEnd} collisionDetection={closestCorners}>
        <div
          className="kanban-board-scroll"
          style={{ display: "flex", gap: "var(--spacing-3)", overflowX: "auto", paddingBottom: "var(--spacing-2)" }}
        >
          {COLUMNS.map(col => (
            <KanbanColumn
              key={col}
              id={col}
              tickets={visible.filter(t => t.status === col)}
              conflictTickets={conflictTickets}
              onOpenDetail={handleOpenDetail}
              matchIds={matchIds}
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

      {showNewTicket && (
        <NewTicketModal
          boardId={boardId}
          onClose={() => setShowNewTicket(false)}
          onCreated={(payload) => {
            addTicket({
              id: payload.id,
              sprint_id: payload.sprint_id ?? null,
              type: payload.type,
              title: payload.title,
              status: "todo",
              assignee_id: null,
              files_touched: [],
              commit_sha: null,
              rework_count: 0,
              created_at: new Date().toISOString(),
            })
          }}
        />
      )}

      <ToastContainer toasts={toasts} onDismiss={dismiss} />

      {lastCompleted && (
        <div
          data-testid="completion-badge"
          role="status"
          aria-label={`Ticket ${lastCompleted} completed`}
          className="completion-badge"
          onClick={() => setLastCompleted(null)}
        >
          🎉 {lastCompleted} {dict.kanban.completedSuffix}
        </div>
      )}
    </div>
  )
}
