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

export interface CreateTicketPayload {
  id: string
  sprint_id?: number | null
  board_id?: number | null
  type: string
  title: string
  body?: string | null
  estimate?: string | null
}

export interface Sprint {
  id: number
  board_id: number
  goal: string | null
  starts_at: string | null
  ends_at: string | null
  status: string
  capacity_points: number | null
  created_at: string
}

export interface CreateSprintPayload {
  name: string
  start_date?: string | null
  end_date?: string | null
}

export interface Agent {
  id: number
  name: string
  role_scrum: string
}

export interface AgentStats {
  agent_id: number
  claimed: number
  completed: number
  rejected: number
  avg_seconds_to_complete: number | null
}

export interface SearchResult {
  id: string
  title: string
  score: number
}

let _bearerToken: string | null = null

export function setBearerToken(token: string | null): void {
  _bearerToken = token
}

function _authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  return _bearerToken
    ? { Authorization: `Bearer ${_bearerToken}`, ...extra }
    : { ...extra }
}

export const apiClient = {
  async getTickets(): Promise<Ticket[]> {
    const res = await fetch("/api/tickets", { headers: _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch tickets")
    return res.json()
  },

  async transitionTicket(ticketId: string, status: string): Promise<Ticket> {
    const res = await fetch(`/api/tickets/${ticketId}/transition`, {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ status }),
    })
    if (!res.ok) throw new Error(`Failed to transition ticket ${ticketId}`)
    return res.json()
  },

  async getTicketDetail(ticketId: string): Promise<TicketDetail> {
    const res = await fetch(`/api/tickets/${ticketId}`, { headers: _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch ticket ${ticketId}`)
    return res.json()
  },

  async getCriteria(ticketId: string): Promise<Criterion[]> {
    const res = await fetch(`/api/tickets/${ticketId}/criteria`, { headers: _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch criteria for ${ticketId}`)
    return res.json()
  },

  async getEvents(ticketId: string): Promise<TicketEvent[]> {
    const res = await fetch(`/api/tickets/${ticketId}/events`, { headers: _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch events for ${ticketId}`)
    return res.json()
  },

  async getComments(ticketId: string): Promise<Comment[]> {
    const res = await fetch(`/api/tickets/${ticketId}/comments`, { headers: _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch comments for ${ticketId}`)
    return res.json()
  },

  async postComment(ticketId: string, body: string): Promise<Comment> {
    const res = await fetch(`/api/tickets/${ticketId}/comments`, {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ body }),
    })
    if (!res.ok) throw new Error(`Failed to post comment on ${ticketId}`)
    return res.json()
  },

  async createTicket(payload: CreateTicketPayload): Promise<Ticket> {
    const res = await fetch("/api/tickets", {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error("Failed to create ticket")
    return res.json()
  },

  async searchTickets(query: string, limit = 10): Promise<SearchResult[]> {
    const res = await fetch("/api/tickets/search", {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ query, top_n: limit }),
    })
    if (!res.ok) throw new Error("Search failed")
    const data = await res.json()
    return data.results
  },

  async getSprints(boardId: number): Promise<Sprint[]> {
    const res = await fetch(`/api/boards/${boardId}/sprints`, { headers: _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch sprints")
    return res.json()
  },

  async createSprint(boardId: number, payload: CreateSprintPayload): Promise<Sprint> {
    const res = await fetch(`/api/boards/${boardId}/sprints`, {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error("Failed to create sprint")
    return res.json()
  },

  async planSprint(boardId: number, capacityPoints: number): Promise<{
    proposed_tickets: { ticket_id: string; title: string; estimate: string | null; points: number }[]
    total_points: number
    capacity_points: number
    unscheduled: { ticket_id: string; title: string; points: number }[]
  }> {
    const res = await fetch(`/api/boards/${boardId}/plan-sprint`, {
      method: "POST",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ capacity_points: capacityPoints }),
    })
    if (!res.ok) throw new Error("Failed to plan sprint")
    return res.json()
  },

  async getSprintReport(sprintId: number): Promise<{
    sprint_id: number
    velocity_points: number
    rework_rate: number
    top_blockers: string[]
    ai_narrative: string
  }> {
    const res = await fetch(`/api/sprints/${sprintId}/report`, {
      method: "POST",
      headers: _authHeaders(),
    })
    if (!res.ok) throw new Error("Failed to generate sprint report")
    return res.json()
  },

  async patchSprint(sprintId: number, status: string): Promise<Sprint> {
    const res = await fetch(`/api/sprints/${sprintId}`, {
      method: "PATCH",
      headers: _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ status }),
    })
    if (!res.ok) throw new Error(`Failed to update sprint ${sprintId}`)
    return res.json()
  },

  async getAgents(): Promise<Agent[]> {
    const res = await fetch("/api/agents", { headers: _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch agents")
    return res.json()
  },

  async getAgentStats(agentId: number): Promise<AgentStats> {
    const res = await fetch(`/api/agents/${agentId}/stats`, { headers: _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch stats for agent ${agentId}`)
    return res.json()
  },

  async deleteAgent(agentId: number): Promise<void> {
    const res = await fetch(`/api/agents/${agentId}`, {
      method: "DELETE",
      headers: _authHeaders(),
    })
    if (!res.ok) throw new Error(`Failed to delete agent ${agentId}`)
  },
}
