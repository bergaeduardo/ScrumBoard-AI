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
}
