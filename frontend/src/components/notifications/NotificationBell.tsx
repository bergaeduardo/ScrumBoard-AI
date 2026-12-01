"use client"
import { useState } from "react"
import type { Notification } from "@/src/hooks/useNotifications"

export function NotificationBell({
  notifications,
  unreadCount,
  onMarkAllRead,
}: {
  notifications: Notification[]
  unreadCount: number
  onMarkAllRead: () => void
}) {
  const [open, setOpen] = useState(false)

  return (
    <div style={{ position: "relative" }}>
      <button
        data-testid="notification-bell"
        className="notif-bell-btn"
        onClick={() => setOpen((v) => !v)}
        aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
        aria-expanded={open}
      >
        🔔
        {unreadCount > 0 && (
          <span
            data-testid="notification-badge"
            className="notif-badge"
          >
            {unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          data-testid="notification-dropdown"
          className="notif-dropdown"
          role="menu"
        >
          <div className="notif-dropdown-header">
            <span>Notifications</span>
            <button
              data-testid="mark-all-read"
              className="notif-mark-read-btn"
              onClick={() => { onMarkAllRead(); setOpen(false) }}
            >
              Mark all as read
            </button>
          </div>

          {notifications.length === 0 ? (
            <p className="notif-empty">No notifications yet</p>
          ) : (
            notifications.map((n) => (
              <div
                key={n.id}
                className="notif-item"
                data-unread={n.read ? "false" : "true"}
              >
                {n.message}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  )
}
