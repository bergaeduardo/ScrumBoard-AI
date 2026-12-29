"use client"
import { useState, useEffect } from "react"
import type { Comment } from "@/src/lib/api-client"
import { apiClient } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"

interface Props {
  ticketId: string
}

export function CommentBox({ ticketId }: Props) {
  const [comments, setComments] = useState<Comment[]>([])
  const [text, setText] = useState("")
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    apiClient.getComments(ticketId).then(setComments).catch(() => {/* non-critical */})
  }, [ticketId])

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    setSubmitting(true)
    try {
      const comment = await apiClient.postComment(ticketId, text.trim())
      setComments(prev => [...prev, comment])
      setText("")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div>
      {comments.length > 0 && (
        <ul style={{ listStyle: "none", padding: 0, margin: "0 0 12px" }}>
          {comments.map(c => (
            <li
              key={c.id}
              data-testid={`comment-${c.id}`}
              style={{
                padding: "8px 10px",
                marginBottom: "6px",
                background: "#f8fafc",
                borderRadius: "6px",
                fontSize: "13px",
                border: "1px solid #e2e8f0",
              }}
            >
              <div data-testid={`comment-body-${c.id}`}>{c.body}</div>
              <div style={{ color: "#94a3b8", fontSize: "11px", marginTop: "4px" }}>
                {c.author_id != null ? `${dict.common.agentPrefix} ${c.author_id}` : dict.comments.unknownAuthor} ·{" "}
                {new Date(c.created_at).toLocaleString()}
              </div>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
        <textarea
          data-testid="comment-input"
          value={text}
          onChange={e => setText(e.target.value)}
          placeholder={dict.comments.placeholder}
          rows={3}
          style={{
            width: "100%",
            padding: "8px",
            borderRadius: "6px",
            border: "1px solid #e2e8f0",
            fontSize: "13px",
            resize: "vertical",
            boxSizing: "border-box",
          }}
        />
        <button
          data-testid="comment-submit"
          type="submit"
          disabled={submitting || !text.trim()}
          style={{
            alignSelf: "flex-end",
            padding: "6px 16px",
            background: "#3b82f6",
            color: "white",
            border: "none",
            borderRadius: "6px",
            cursor: submitting ? "not-allowed" : "pointer",
            fontSize: "13px",
            fontWeight: 500,
          }}
        >
          {submitting ? dict.comments.posting : dict.comments.post}
        </button>
      </form>
    </div>
  )
}
