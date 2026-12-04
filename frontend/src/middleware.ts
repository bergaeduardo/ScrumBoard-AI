import { NextResponse, type NextRequest } from "next/server"

// Optimistic check only: the middleware runs on the Edge Runtime, which cannot
// reach the database. Instead of calling /api/auth/get-session over HTTP from
// inside the container (a loopback hop that can silently fail and send every
// logged-in user back to /login), it only checks that the Better Auth session
// cookie exists. The full session validation happens server-side in
// src/lib/require-session.ts (called from each protected layout), and the
// Python API validates the EdDSA JWT on every data request.
const SESSION_COOKIES = [
  "better-auth.session_token",
  "__Secure-better-auth.session_token",
]

export function middleware(request: NextRequest) {
  if (process.env.E2E_SKIP_AUTH === "true") {
    return NextResponse.next()
  }

  const hasSessionCookie = SESSION_COOKIES.some(
    (name) => !!request.cookies.get(name)?.value,
  )

  if (!hasSessionCookie) {
    return NextResponse.redirect(new URL("/login", request.url))
  }

  return NextResponse.next()
}

export const config = {
  matcher: ["/board/:path*", "/admin/:path*", "/agents/:path*", "/sprints/:path*"],
}
