export interface Ticket {
  id: string
  sprint_id: number | null
  type: string
  title: string
  status: string
  assignee_id: number | null
  files_touched: string[]
  commit_sha: string | null
  rework_count: number
  created_at: string
}

export interface TicketDetail extends Ticket {
  body: string | null
  estimate: string | null
}

export interface Criterion {
  id: number
  ticket_id: string
  description: string
  runner: string
  target: string
  passed: boolean | null
  output_digest: string | null
  last_run_at: string | null
}

export interface TicketEvent {
  id: number
  type: string
  actor_id: number | null
  ticket_id: string
  payload: Record<string, unknown>
  created_at: string
}

export interface Comment {
  id: number
  ticket_id: string
  author_id: number | null
  body: string
  created_at: string
}

export const apiClient = {
  async getTickets(): Promise<Ticket[]> {
    const res = await fetch("/api/tickets")
    if (!res.ok) throw new Error("Failed to fetch tickets")
    return res.json()
  },

  async transitionTicket(ticketId: string, status: string): Promise<Ticket> {
    const res = await fetch(`/api/tickets/${ticketId}/transition`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    })
    if (!res.ok) throw new Error(`Failed to transition ticket ${ticketId}`)
    return res.json()
  },

  async getTicketDetail(ticketId: string): Promise<TicketDetail> {
    const res = await fetch(`/api/tickets/${ticketId}`)
    if (!res.ok) throw new Error(`Failed to fetch ticket ${ticketId}`)
    return res.json()
  },

  async getCriteria(ticketId: string): Promise<Criterion[]> {
    const res = await fetch(`/api/tickets/${ticketId}/criteria`)
    if (!res.ok) throw new Error(`Failed to fetch criteria for ${ticketId}`)
    return res.json()
  },

  async getEvents(ticketId: string): Promise<TicketEvent[]> {
    const res = await fetch(`/api/tickets/${ticketId}/events`)
    if (!res.ok) throw new Error(`Failed to fetch events for ${ticketId}`)
    return res.json()
  },

  async postComment(ticketId: string, body: string): Promise<Comment> {
    const res = await fetch(`/api/tickets/${ticketId}/comments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body }),
    })
    if (!res.ok) throw new Error(`Failed to post comment on ${ticketId}`)
    return res.json()
  },
}
