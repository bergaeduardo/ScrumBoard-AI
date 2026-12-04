import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params
  const res = await fetch(`${API}/tickets/${id}`, {
    headers: {
      Authorization: req.headers.get("authorization") ?? "",
      Cookie: req.headers.get("cookie") ?? "",
    },
  })
  const data = await res.json()
  return Response.json(data, { status: res.status })
}
