"use client"
import { usePathname } from "next/navigation"
import Link from "next/link"

const links = [
  { href: "/board",   label: "Board" },
  { href: "/sprints", label: "Sprints" },
  { href: "/agents",  label: "Agents" },
  { href: "/admin",   label: "Admin" },
]

export function Navbar() {
  const pathname = usePathname()

  return (
    <nav className="nav">
      <span className="nav-brand">ScrumBoard-AI</span>
      {links.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          className="nav-link"
          aria-current={pathname.startsWith(href) ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  )
}
