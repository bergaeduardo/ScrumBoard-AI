"use client"
import { useState, useEffect, useRef } from "react"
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
import { KanbanColumn } from "./KanbanColumn"
import { TicketDetail } from "@/src/components/ticket/TicketDetail"
import { ToastContainer } from "@/src/components/notifications/ToastContainer"
import { NotificationBell } from "@/src/components/notifications/NotificationBell"
import { useNotifications } from "@/src/hooks/useNotifications"

const COLUMNS = ["todo", "in_progress", "in_review", "blocked", "done"] as const

const TICKET_TYPES = ["story", "bug", "task", "spike"] as const

function NewTicketModal({ onClose, onCreated, boardId }: {
  onClose: () => void
  onCreated: (ticket: CreateTicketPayload) => void
  boardId: number
}) {
  const [title, setTitle] = useState("")
  const [type, setType] = useState<string>("story")
  const [estimate, setEstimate] = useState("")
  const [sprintId, setSprintId] = useState<string>("")
  const [sprints, setSprints] = useState<{ id: number; goal: string | null }[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [err, setErr] = useState<string | null>(null)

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
      const payload: CreateTicketPayload = {
        id,
        type,
        title: title.trim(),
        estimate: estimate || null,
        sprint_id: sprintId ? Number(sprintId) : null,
        board_id: boardId,
      }
      await apiClient.createTicket(payload)
      onCreated({ ...payload, id })
      onClose()
    } catch {
      setErr("Failed to create ticket")
      setSubmitting(false)
    }
  }

  return (
    <div
      data-testid="new-ticket-overlay"
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)",
        display: "flex", alignItems: "center", justifyContent: "center", zIndex: 2000,
      }}
      onClick={e => { if (e.target === e.currentTarget) onClose() }}
    >
      <form
        data-testid="new-ticket-modal"
        onSubmit={handleSubmit}
        style={{
          background: "white", borderRadius: "8px", padding: "24px", minWidth: "360px",
          boxShadow: "0 8px 32px rgba(0,0,0,0.2)",
        }}
      >
        <h2 style={{ margin: "0 0 16px", fontSize: "18px", fontWeight: 700 }}>New Ticket</h2>
        {err && <p role="alert" style={{ color: "#ef4444", marginBottom: "12px" }}>{err}</p>}
        <label style={{ display: "block", marginBottom: "12px" }}>
          <span style={{ fontSize: "13px", fontWeight: 500, display: "block", marginBottom: "4px" }}>Title *</span>
          <input
            data-testid="ticket-title-input"
            value={title}
            onChange={e => setTitle(e.target.value)}
            required
            style={{ width: "100%", padding: "8px", border: "1px solid #e2e8f0", borderRadius: "4px", boxSizing: "border-box" }}
          />
        </label>
        <label style={{ display: "block", marginBottom: "12px" }}>
          <span style={{ fontSize: "13px", fontWeight: 500, display: "block", marginBottom: "4px" }}>Type</span>
          <select
            data-testid="ticket-type-select"
            value={type}
            onChange={e => setType(e.target.value)}
            style={{ width: "100%", padding: "8px", border: "1px solid #e2e8f0", borderRadius: "4px" }}
          >
            {TICKET_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label style={{ display: "block", marginBottom: "12px" }}>
          <span style={{ fontSize: "13px", fontWeight: 500, display: "block", marginBottom: "4px" }}>Sprint</span>
          <select
            data-testid="ticket-sprint-select"
            value={sprintId}
            onChange={e => setSprintId(e.target.value)}
            style={{ width: "100%", padding: "8px", border: "1px solid #e2e8f0", borderRadius: "4px" }}
          >
            <option value="">No sprint</option>
            {sprints.map(s => (
              <option key={s.id} value={s.id}>
                {s.goal ?? `Sprint ${s.id}`}
              </option>
            ))}
          </select>
        </label>
        <label style={{ display: "block", marginBottom: "16px" }}>
          <span style={{ fontSize: "13px", fontWeight: 500, display: "block", marginBottom: "4px" }}>Estimate</span>
          <input
            data-testid="ticket-estimate-input"
            value={estimate}
            onChange={e => setEstimate(e.target.value)}
            placeholder="e.g. 3"
            style={{ width: "100%", padding: "8px", border: "1px solid #e2e8f0", borderRadius: "4px", boxSizing: "border-box" }}
          />
        </label>
        <div style={{ display: "flex", gap: "8px", justifyContent: "flex-end" }}>
          <button type="button" onClick={onClose} style={{ padding: "8px 16px", borderRadius: "4px", border: "1px solid #e2e8f0", cursor: "pointer" }}>
            Cancel
          </button>
          <button
            type="submit"
            data-testid="submit-ticket-btn"
            disabled={submitting}
            style={{ padding: "8px 16px", borderRadius: "4px", background: "#3b82f6", color: "white", border: "none", cursor: "pointer", fontWeight: 600 }}
          >
            {submitting ? "Creating…" : "Create"}
          </button>
        </div>
      </form>
    </div>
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

  // Semantic search
  useEffect(() => {
    if (!searchQuery.trim()) {
      setMatchIds(null)
      return
    }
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

  // Apply real-time SSE events and show toasts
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
    useSensor(PointerSensor, {
      activationConstraint: { distance: 8 },
    }),
  )

  const sprintIds = [...new Set(
    tickets.map(t => t.sprint_id).filter((id): id is number => id !== null)
  )].sort((a, b) => a - b)

  const visible = selectedSprint !== ""
    ? tickets.filter(t => t.sprint_id === selectedSprint)
    : tickets

  const isMatch = (id: string) => matchIds === null || matchIds.has(id)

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

  if (loading) return <p data-testid="board-loading">Loading…</p>
  if (error) return <p role="alert">{error}</p>

  return (
    <div>
      <div style={{ marginBottom: "16px", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", justifyContent: "space-between" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <label htmlFor="sprint-filter" style={{ fontSize: "14px", fontWeight: 500 }}>
          Sprint:
        </label>
        <select
          id="sprint-filter"
          data-testid="sprint-filter"
          value={selectedSprint}
          onChange={e => setSelectedSprint(e.target.value ? Number(e.target.value) : "")}
          style={{ padding: "4px 8px", borderRadius: "4px", border: "1px solid #e2e8f0" }}
        >
          <option value="">All sprints</option>
          {sprintIds.map(id => (
            <option key={id} value={id}>
              Sprint {id}
            </option>
          ))}
        </select>

        <div style={{ display: "flex", alignItems: "center", gap: "4px", marginLeft: "auto" }}>
          <input
            data-testid="search-input"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder="Search tickets…"
            style={{ padding: "4px 8px", borderRadius: "4px", border: "1px solid #e2e8f0", width: "200px" }}
          />
          {searchQuery && (
            <button
              data-testid="search-clear"
              onClick={() => { setSearchQuery(""); setMatchIds(null) }}
              style={{ padding: "4px 8px", borderRadius: "4px", border: "1px solid #e2e8f0", cursor: "pointer" }}
            >
              ✕
            </button>
          )}
          <button
            data-testid="new-ticket-btn"
            onClick={() => setShowNewTicket(true)}
            style={{
              padding: "6px 12px", borderRadius: "4px", background: "#3b82f6",
              color: "white", border: "none", cursor: "pointer", fontWeight: 600, fontSize: "13px",
            }}
          >
            + New Ticket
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
        <div style={{ display: "flex", gap: "12px", overflowX: "auto" }}>
          {COLUMNS.map(col => (
            <KanbanColumn
              key={col}
              id={col}
              tickets={visible.filter(t => t.status === col)}
              conflictTickets={conflictTickets}
              onOpenDetail={setSelectedTicketId}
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
          onClick={() => setLastCompleted(null)}
          style={{
            position: "fixed",
            top: "20px",
            right: "20px",
            background: "#10b981",
            color: "white",
            padding: "12px 20px",
            borderRadius: "8px",
            fontWeight: 600,
            zIndex: 1000,
            cursor: "pointer",
            boxShadow: "0 4px 12px rgba(16,185,129,0.4)",
          }}
        >
          🎉 {lastCompleted} done!
        </div>
      )}
    </div>
  )
}
