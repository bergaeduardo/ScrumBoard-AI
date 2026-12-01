"use client"
import { useState, useCallback } from "react"
import type { BoardEvent } from "./useBoardEvents"

export interface Notification {
  id: string
  message: string
  event_type: string
  read: boolean
  timestamp: number
}

export function useNotifications() {
  const [notifications, setNotifications] = useState<Notification[]>([])

  const addNotification = useCallback((event: BoardEvent) => {
    if (!event.event_type) return
    const id = `notif-${Date.now()}-${Math.random().toString(36).slice(2)}`
    const eventLabel = event.event_type.replace(/_/g, " ")
    const message = event.ticket_id ? `${eventLabel}: ${event.ticket_id}` : eventLabel

    setNotifications((prev) => [
      { id, message, event_type: event.event_type, read: false, timestamp: Date.now() },
      ...prev.slice(0, 49),
    ])
  }, [])

  const markAllRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })))
  }, [])

  const unreadCount = notifications.filter((n) => !n.read).length

  return { notifications, addNotification, markAllRead, unreadCount }
}
