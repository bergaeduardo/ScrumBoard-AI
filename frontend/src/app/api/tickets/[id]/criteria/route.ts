import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params
  const res = await fetch(`${API}/tickets/${id}/criteria`, {
    headers: {
      Authorization: req.headers.get("authorization") ?? "",
      Cookie: req.headers.get("cookie") ?? "",
    },
  })
  const data = await res.json()
  return Response.json(data, { status: res.status })
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params
  const body = await req.json()
  const res = await fetch(`${API}/tickets/${id}/criteria`, {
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
