import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url)
  const sprintId = searchParams.get("sprint_id")
  const url = sprintId ? `${API}/tickets?sprint_id=${sprintId}` : `${API}/tickets`
  const res = await fetch(url, {
    headers: {
      Authorization: req.headers.get("authorization") ?? "",
      Cookie: req.headers.get("cookie") ?? "",
    },
  })
  const data = await res.json()
  return Response.json(data, { status: res.status })
}

export async function POST(req: NextRequest) {
  const body = await req.json()
  const res = await fetch(`${API}/tickets`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: req.headers.get("authorization") ?? "",
      Cookie: req.headers.get("cookie") ?? "",
      "Idempotency-Key": req.headers.get("idempotency-key") ?? "",
    },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  return Response.json(data, { status: res.status })
}
