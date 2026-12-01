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
        onClick={() => setOpen((v) => !v)}
        aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
        style={{
          background: "none",
          border: "1px solid #475569",
          borderRadius: "6px",
          color: "white",
          cursor: "pointer",
          fontSize: "16px",
          padding: "4px 10px",
          position: "relative",
          display: "flex",
          alignItems: "center",
          gap: "4px",
        }}
      >
        🔔
        {unreadCount > 0 && (
          <span
            data-testid="notification-badge"
            style={{
              background: "#ef4444",
              color: "white",
              borderRadius: "10px",
              fontSize: "11px",
              fontWeight: 700,
              padding: "1px 5px",
              minWidth: "18px",
              textAlign: "center",
            }}
          >
            {unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          data-testid="notification-dropdown"
          style={{
            position: "absolute",
            top: "calc(100% + 8px)",
            right: 0,
            background: "#1e293b",
            border: "1px solid #334155",
            borderRadius: "8px",
            minWidth: "280px",
            maxHeight: "320px",
            overflowY: "auto",
            zIndex: 1000,
            boxShadow: "0 8px 24px rgba(0,0,0,0.4)",
          }}
        >
          <div style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "10px 14px",
            borderBottom: "1px solid #334155",
          }}>
            <span style={{ color: "white", fontWeight: 600, fontSize: "13px" }}>Notifications</span>
            <button
              data-testid="mark-all-read"
              onClick={() => { onMarkAllRead(); setOpen(false) }}
              style={{
                background: "none",
                border: "none",
                color: "#94a3b8",
                cursor: "pointer",
                fontSize: "12px",
              }}
            >
              Mark all as read
            </button>
          </div>

          {notifications.length === 0 ? (
            <p style={{ color: "#64748b", fontSize: "13px", padding: "16px 14px", margin: 0 }}>
              No notifications yet
            </p>
          ) : (
            notifications.map((n) => (
              <div
                key={n.id}
                style={{
                  padding: "10px 14px",
                  borderBottom: "1px solid #1e293b",
                  background: n.read ? "transparent" : "rgba(59,130,246,0.08)",
                  fontSize: "13px",
                  color: n.read ? "#94a3b8" : "#e2e8f0",
                }}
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
