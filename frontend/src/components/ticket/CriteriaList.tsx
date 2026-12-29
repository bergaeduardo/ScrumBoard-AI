import type { Criterion } from "@/src/lib/api-client"
import { dict } from "@/src/lib/i18n"

interface Props {
  criteria: Criterion[]
}

export function CriteriaList({ criteria }: Props) {
  if (criteria.length === 0) {
    return <p style={{ color: "#64748b", fontSize: "13px" }}>{dict.ticketDetail.noCriteria}</p>
  }

  return (
    <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {criteria.map(c => (
        <li
          key={c.id}
          data-testid={`criterion-${c.id}`}
          style={{
            padding: "8px 10px",
            marginBottom: "6px",
            border: "1px solid #e2e8f0",
            borderRadius: "6px",
            fontSize: "13px",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "4px" }}>
            <span
              data-testid={`criterion-badge-${c.id}`}
              style={{
                padding: "1px 7px",
                borderRadius: "10px",
                fontSize: "11px",
                fontWeight: 600,
                background: c.passed === true ? "#dcfce7" : c.passed === false ? "#fee2e2" : "#f1f5f9",
                color: c.passed === true ? "#16a34a" : c.passed === false ? "#dc2626" : "#64748b",
              }}
            >
              {c.passed === true ? "passed" : c.passed === false ? "failed" : "pending"}
            </span>
            <span>{c.description}</span>
          </div>
          {c.output_digest && (
            <div
              data-testid={`criterion-digest-${c.id}`}
              style={{ fontFamily: "monospace", fontSize: "11px", color: "#64748b" }}
            >
              {c.output_digest}
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}
