import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function GET(req: NextRequest) {
  const upstream = await fetch(`${API}/stream`, {
    headers: { Cookie: req.headers.get("cookie") ?? "" },
  })
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive",
      "X-Accel-Buffering": "no",
    },
  })
}
