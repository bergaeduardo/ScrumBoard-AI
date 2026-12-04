import { NextResponse, type NextRequest } from "next/server"

const INTERNAL_AUTH_BASE =
  process.env.BETTER_AUTH_URL ?? "http://localhost:3000"

export async function middleware(request: NextRequest) {
  if (process.env.E2E_SKIP_AUTH === "true") {
    return NextResponse.next()
  }

  const { pathname } = request.nextUrl
  const protectedPrefixes = ["/board", "/admin", "/agents", "/sprints"]

  if (protectedPrefixes.some(prefix => pathname.startsWith(prefix))) {
    // Edge Runtime can't import Node.js modules (pg, etc.), so we validate the
    // session via an internal HTTP call. BETTER_AUTH_URL tells us where the
    // Next.js server is reachable from inside the same container (loopback or
    // Docker service name). We always forward the original cookie header so
    // Better Auth can resolve the session token.
    const sessionRes = await fetch(
      `${INTERNAL_AUTH_BASE}/api/auth/get-session`,
      {
        headers: { cookie: request.headers.get("cookie") ?? "" },
        // Abort quickly so a container boot hiccup doesn't block the UI
        signal: AbortSignal.timeout(5000),
      },
    ).catch(() => null)

    const session = sessionRes?.ok
      ? await sessionRes.json().catch(() => null)
      : null

    if (!session?.user) {
      return NextResponse.redirect(new URL("/login", request.url))
    }
  }

  return NextResponse.next()
}

export const config = {
  matcher: ["/board/:path*", "/admin/:path*", "/agents/:path*", "/sprints/:path*"],
}
