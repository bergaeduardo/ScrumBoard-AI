import { NextResponse, type NextRequest } from "next/server"

export async function middleware(request: NextRequest) {
  if (process.env.E2E_SKIP_AUTH === "true") {
    return NextResponse.next()
  }

  const { pathname } = request.nextUrl

  if (pathname.startsWith("/board")) {
    const sessionRes = await fetch(
      `${request.nextUrl.origin}/api/auth/get-session`,
      { headers: { cookie: request.headers.get("cookie") ?? "" } },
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
  matcher: ["/board/:path*"],
}
