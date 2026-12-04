import { headers } from "next/headers"
import { redirect } from "next/navigation"
import { auth } from "@/src/lib/auth"

/**
 * Full server-side session validation for protected routes.
 * Runs in the Node.js runtime (layouts are Server Components), so it calls
 * Better Auth directly — no HTTP hop. A forged or expired cookie that passed
 * the optimistic middleware check is rejected here.
 */
export async function requireSession() {
  const session = await auth.api.getSession({ headers: await headers() })
  if (!session?.user) {
    redirect("/login")
  }
  return session
}
