import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params
  const res = await fetch(`${API}/tickets/${id}/comments`, {
    headers: { Cookie: req.headers.get("cookie") ?? "" },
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
  const res = await fetch(`${API}/tickets/${id}/comments`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Cookie: req.headers.get("cookie") ?? "",
    },
    body: JSON.stringify(body),
  })
  const data = await res.json()
  return Response.json(data, { status: res.status })
}
