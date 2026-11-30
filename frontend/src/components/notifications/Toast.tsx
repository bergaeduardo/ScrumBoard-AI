"use client"
import type { Toast as ToastData } from "@/src/hooks/useToasts"

const BG: Record<ToastData["type"], string> = {
  info: "#3b82f6",
  success: "#22c55e",
  warning: "#f59e0b",
}

export function Toast({ toast, onDismiss }: { toast: ToastData; onDismiss: (id: string) => void }) {
  return (
    <div
      data-testid="toast"
      style={{
        display: "flex",
        alignItems: "center",
        gap: "10px",
        background: BG[toast.type],
        color: "white",
        padding: "10px 14px",
        borderRadius: "8px",
        fontSize: "13px",
        boxShadow: "0 4px 12px rgba(0,0,0,0.25)",
        minWidth: "240px",
        maxWidth: "360px",
        animation: "fadeIn 0.2s ease",
      }}
    >
      <span style={{ flex: 1 }}>{toast.message}</span>
      <button
        data-testid="toast-dismiss"
        onClick={() => onDismiss(toast.id)}
        style={{
          background: "none",
          border: "none",
          color: "white",
          cursor: "pointer",
          fontSize: "16px",
          lineHeight: 1,
          padding: "0 2px",
          opacity: 0.8,
        }}
        aria-label="Dismiss notification"
      >
        ×
      </button>
    </div>
  )
}
