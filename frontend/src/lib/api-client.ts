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
  priority: string | null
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
  priority?: string | null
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

interface _JwtCache {
  token: string
  exp: number
}

let _jwtCache: _JwtCache | null = null

function _decodeJwtExp(token: string): number | null {
  try {
    const parts = token.split(".")
    if (parts.length !== 3) return null
    const pad = parts[1].length % 4
    const b64 = parts[1] + (pad ? "=".repeat(4 - pad) : "")
    const payload = JSON.parse(atob(b64.replace(/-/g, "+").replace(/_/g, "/")))
    return typeof payload.exp === "number" ? payload.exp : null
  } catch {
    return null
  }
}

async function _getJwt(): Promise<string | null> {
  const now = Math.floor(Date.now() / 1000)
  if (_jwtCache && _jwtCache.exp - now > 60) {
    return _jwtCache.token
  }
  try {
    const res = await fetch("/api/auth/token", { credentials: "include" })
    if (!res.ok) return null
    const data = await res.json()
    const token: string | undefined = data?.token
    if (!token) return null
    const exp = _decodeJwtExp(token)
    if (exp) _jwtCache = { token, exp }
    return token
  } catch {
    return null
  }
}

async function _authHeaders(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const token = await _getJwt()
  return token ? { Authorization: `Bearer ${token}`, ...extra } : { ...extra }
}

// Un UUID por acción del usuario (un click, un drop), generado una sola vez
// al entrar a la función mutante y reutilizado en cualquier reintento de esa
// misma invocación — nunca uno nuevo por intento.
function _newIdempotencyKey(): string {
  return crypto.randomUUID()
}

export const apiClient = {
  async getTickets(): Promise<Ticket[]> {
    const res = await fetch("/api/tickets", { headers: await _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch tickets")
    return res.json()
  },

  async transitionTicket(ticketId: string, status: string): Promise<TicketDetail> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/tickets/${ticketId}/transition`, {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify({ status }),
    })
    if (!res.ok) throw new Error(`Failed to transition ticket ${ticketId}`)
    return res.json()
  },

  async getTicketDetail(ticketId: string): Promise<TicketDetail> {
    const res = await fetch(`/api/tickets/${ticketId}`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch ticket ${ticketId}`)
    return res.json()
  },

  async getCriteria(ticketId: string): Promise<Criterion[]> {
    const res = await fetch(`/api/tickets/${ticketId}/criteria`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch criteria for ${ticketId}`)
    return res.json()
  },

  async editTicket(ticketId: string, changes: { estimate?: string | null; assignee_id?: number | null }): Promise<TicketDetail> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/tickets/${ticketId}`, {
      method: "PATCH",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify(changes),
    })
    if (!res.ok) throw new Error(`Failed to edit ticket ${ticketId}`)
    return res.json()
  },

  async createCriterion(ticketId: string, payload: { description: string; runner: string; target: string }): Promise<Criterion> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/tickets/${ticketId}/criteria`, {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error(`Failed to create criterion for ${ticketId}`)
    return res.json()
  },

  async editCriterion(ticketId: string, criterionId: number, changes: { description?: string; runner?: string; target?: string }): Promise<Criterion> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/tickets/${ticketId}/criteria/${criterionId}`, {
      method: "PATCH",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify(changes),
    })
    if (!res.ok) throw new Error(`Failed to edit criterion ${criterionId}`)
    return res.json()
  },

  async getEvents(ticketId: string): Promise<TicketEvent[]> {
    const res = await fetch(`/api/tickets/${ticketId}/events`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch events for ${ticketId}`)
    return res.json()
  },

  async getComments(ticketId: string): Promise<Comment[]> {
    const res = await fetch(`/api/tickets/${ticketId}/comments`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch comments for ${ticketId}`)
    return res.json()
  },

  async postComment(ticketId: string, body: string): Promise<Comment> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/tickets/${ticketId}/comments`, {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify({ body }),
    })
    if (!res.ok) throw new Error(`Failed to post comment on ${ticketId}`)
    return res.json()
  },

  async createTicket(payload: CreateTicketPayload): Promise<Ticket> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch("/api/tickets", {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error("Failed to create ticket")
    return res.json()
  },

  async searchTickets(query: string, limit = 10): Promise<SearchResult[]> {
    const res = await fetch("/api/tickets/search", {
      method: "POST",
      headers: await _authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ query, top_n: limit }),
    })
    if (!res.ok) throw new Error("Search failed")
    const data = await res.json()
    return data.results
  },

  async getSprints(boardId: number): Promise<Sprint[]> {
    const res = await fetch(`/api/boards/${boardId}/sprints`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch sprints")
    return res.json()
  },

  async createSprint(boardId: number, payload: CreateSprintPayload): Promise<Sprint> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/boards/${boardId}/sprints`, {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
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
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/boards/${boardId}/plan-sprint`, {
      method: "POST",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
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
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/sprints/${sprintId}/report`, {
      method: "POST",
      headers: await _authHeaders({ "Idempotency-Key": idempotencyKey }),
    })
    if (!res.ok) throw new Error("Failed to generate sprint report")
    return res.json()
  },

  async patchSprint(sprintId: number, status: string): Promise<Sprint> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/sprints/${sprintId}`, {
      method: "PATCH",
      headers: await _authHeaders({
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      }),
      body: JSON.stringify({ status }),
    })
    if (!res.ok) throw new Error(`Failed to update sprint ${sprintId}`)
    return res.json()
  },

  async getAgents(): Promise<Agent[]> {
    const res = await fetch("/api/agents", { headers: await _authHeaders() })
    if (!res.ok) throw new Error("Failed to fetch agents")
    return res.json()
  },

  async getAgentStats(agentId: number): Promise<AgentStats> {
    const res = await fetch(`/api/agents/${agentId}/stats`, { headers: await _authHeaders() })
    if (!res.ok) throw new Error(`Failed to fetch stats for agent ${agentId}`)
    return res.json()
  },

  async deleteAgent(agentId: number): Promise<void> {
    const idempotencyKey = _newIdempotencyKey()
    const res = await fetch(`/api/agents/${agentId}`, {
      method: "DELETE",
      headers: await _authHeaders({ "Idempotency-Key": idempotencyKey }),
    })
    if (!res.ok) throw new Error(`Failed to delete agent ${agentId}`)
  },
}
