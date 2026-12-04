import type { ReactNode } from "react"
import { requireSession } from "@/src/lib/require-session"

// Session validated on every request (cookies make this route dynamic).
export default async function ProtectedLayout({ children }: { children: ReactNode }) {
  await requireSession()
  return <>{children}</>
}
