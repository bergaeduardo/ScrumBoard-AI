"use client"
import type { Toast as ToastData } from "@/src/hooks/useToasts"

const ICON: Record<ToastData["type"], string> = {
  info:    "ℹ",
  success: "✓",
  warning: "⚠",
}

export function Toast({ toast, onDismiss }: { toast: ToastData; onDismiss: (id: string) => void }) {
  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="toast"
      className="toast"
      data-type={toast.type}
    >
      <span className="toast-icon" aria-hidden="true">{ICON[toast.type]}</span>
      <span style={{ flex: 1 }}>{toast.message}</span>
      <button
        data-testid="toast-dismiss"
        className="toast-dismiss"
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss notification"
      >
        ×
      </button>
    </div>
  )
}
