"use client"
import { useEffect, useRef, useState, useCallback } from "react"

export interface BoardEvent {
  event_type: string
  ticket_id?: string
  actor_id?: string
  board_id?: number
  [key: string]: unknown
}

export interface UseBoardEventsResult {
  events: BoardEvent[]
  connected: boolean
  error: string | null
}

const RECONNECT_DELAY_MS = 3000

export function useBoardEvents(boardId: number | null): UseBoardEventsResult {
  const [events, setEvents] = useState<BoardEvent[]>([])
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const esRef = useRef<EventSource | null>(null)
  const reconnectRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const mountedRef = useRef(true)

  const connect = useCallback(() => {
    if (!boardId || !mountedRef.current) return

    const es = new EventSource(`/api/boards/${boardId}/subscribe`)
    esRef.current = es

    es.onopen = () => {
      if (!mountedRef.current) return
      setConnected(true)
      setError(null)
    }

    es.onmessage = (e) => {
      if (!mountedRef.current) return
      try {
        const event: BoardEvent = JSON.parse(e.data)
        setEvents((prev) => [...prev, event])
      } catch {
        // malformed event — skip
      }
    }

    es.onerror = () => {
      if (!mountedRef.current) return
      setConnected(false)
      es.close()
      reconnectRef.current = setTimeout(connect, RECONNECT_DELAY_MS)
    }
  }, [boardId])

  useEffect(() => {
    mountedRef.current = true
    connect()

    return () => {
      mountedRef.current = false
      if (reconnectRef.current) clearTimeout(reconnectRef.current)
      esRef.current?.close()
    }
  }, [connect])

  return { events, connected, error }
}
