"use client"

function buildDates(startsAt: string, endsAt: string): string[] {
  const dates: string[] = []
  const start = new Date(startsAt)
  const end = new Date(endsAt)
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const last = end < today ? end : today

  const cur = new Date(start)
  cur.setHours(0, 0, 0, 0)
  while (cur <= last) {
    dates.push(cur.toISOString().slice(0, 10))
    cur.setDate(cur.getDate() + 1)
  }
  return dates
}

interface BurndownChartProps {
  startsAt: string
  endsAt: string
  capacityPoints: number
}

export function BurndownChart({
  startsAt,
  endsAt,
  capacityPoints,
}: BurndownChartProps) {
  const dates = buildDates(startsAt, endsAt)
  if (dates.length === 0) return null

  const W = 440
  const H = 220
  const PAD = 36

  const chartW = W - PAD * 2
  const chartH = H - PAD * 2
  const totalDays = dates.length - 1

  const points = dates.map((date, i) => {
    const fraction = totalDays > 0 ? i / totalDays : 0
    const remaining = capacityPoints * (1 - fraction)
    const x = PAD + fraction * chartW
    const y = PAD + (fraction * chartH)
    return { x, y, date, remaining: Math.round(remaining) }
  })

  const polylineStr = points.map((p) => `${p.x},${p.y}`).join(" ")

  return (
    <svg
      width={W}
      height={H}
      data-testid="burndown-chart"
      aria-label="Sprint burndown chart"
      style={{ display: "block" }}
    >
      {/* Axes */}
      <line x1={PAD} y1={PAD} x2={PAD} y2={H - PAD} stroke="#e5e7eb" strokeWidth={1} />
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="#e5e7eb" strokeWidth={1} />

      {/* Ideal burndown line */}
      <polyline
        points={polylineStr}
        fill="none"
        stroke="#3b82f6"
        strokeWidth={2}
        strokeLinejoin="round"
      />

      {/* Daily data points */}
      {points.map((p) => (
        <circle
          key={p.date}
          cx={p.x}
          cy={p.y}
          r={4}
          fill="#3b82f6"
          data-testid="burndown-point"
          data-day={p.date}
          data-remaining={p.remaining}
        />
      ))}
    </svg>
  )
}
