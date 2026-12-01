import { type NextRequest } from "next/server"
import http from "http"

const API = process.env.API_URL ?? "http://api:8000"

export const dynamic = "force-dynamic"

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ boardId: string }> },
) {
  const { boardId } = await context.params
  const apiUrl = new URL(`/boards/${boardId}/subscribe`, API)

  return new Promise<Response>((resolve) => {
    const upstream = http.request(
      {
        hostname: apiUrl.hostname,
        port: Number(apiUrl.port) || 8000,
        path: apiUrl.pathname,
        method: "GET",
        headers: { Cookie: req.headers.get("cookie") ?? "" },
      },
      (res) => {
        const stream = new ReadableStream({
          start(controller) {
            res.on("data", (chunk: Buffer) => controller.enqueue(chunk))
            res.on("end", () => controller.close())
            res.on("error", (err) => controller.error(err))
          },
          cancel() {
            res.destroy()
          },
        })
        resolve(
          new Response(stream, {
            status: res.statusCode ?? 200,
            headers: {
              "Content-Type": "text/event-stream",
              "Cache-Control": "no-cache",
              "Connection": "keep-alive",
              "X-Accel-Buffering": "no",
            },
          }),
        )
      },
    )
    upstream.on("error", () => resolve(new Response("upstream error", { status: 502 })))
    upstream.end()
  })
}
