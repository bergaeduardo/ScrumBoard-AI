import { type NextRequest } from "next/server"

const API = process.env.API_URL ?? "http://localhost:8000"

export async function PATCH(
  req: NextRequest,
  context: { params: Promise<{ id: string; criterionId: string }> },
) {
  const { id, criterionId } = await context.params
  const body = await req.json()
  const res = await fetch(`${API}/tickets/${id}/criteria/${criterionId}`, {
    method: "PATCH",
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
