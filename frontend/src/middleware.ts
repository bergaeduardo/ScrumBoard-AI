import { NextResponse, type NextRequest } from "next/server"
import { auth } from "@/src/lib/auth"

export const runtime = "nodejs"

export async function middleware(request: NextRequest) {
  if (process.env.E2E_SKIP_AUTH === "true") {
    return NextResponse.next()
  }

  const { pathname } = request.nextUrl
  const protectedPrefixes = ["/board", "/admin", "/agents", "/sprints"]

  if (protectedPrefixes.some(prefix => pathname.startsWith(prefix))) {
    // Use Better Auth server-side API directly — avoids flaky loopback HTTP
    // fetch inside the container (Edge Runtime doesn't reliably support it).
    const session = await auth.api
      .getSession({ headers: request.headers })
      .catch(() => null)

    if (!session?.user) {
      return NextResponse.redirect(new URL("/login", request.url))
    }
  }

  return NextResponse.next()
}

export const config = {
  matcher: ["/board/:path*", "/admin/:path*", "/agents/:path*", "/sprints/:path*"],
}
