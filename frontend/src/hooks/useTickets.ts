"use client"
import { useState, useEffect, useCallback } from "react"
import { apiClient, type Ticket } from "@/src/lib/api-client"

export function useTickets() {
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadTickets = useCallback(async () => {
    try {
      setLoading(true)
      const data = await apiClient.getTickets()
      setTickets(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load tickets")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadTickets()
  }, [loadTickets])

  const updateTicketStatus = useCallback((ticketId: string, status: string) => {
    setTickets(prev => prev.map(t => t.id === ticketId ? { ...t, status } : t))
  }, [])

  const addTicket = useCallback((ticket: Ticket) => {
    setTickets(prev => [ticket, ...prev])
  }, [])

  return { tickets, loading, error, updateTicketStatus, addTicket }
}
