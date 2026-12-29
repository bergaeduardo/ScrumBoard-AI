"use client"
import { useState } from "react"
import { usePathname } from "next/navigation"
import Link from "next/link"
import { dict } from "@/src/lib/i18n"
import { UserMenu } from "@/src/components/nav/UserMenu"

export function Navbar() {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)

  const links = [
    { href: "/board", label: dict.nav.board },
    { href: "/sprints", label: dict.nav.sprints },
    { href: "/agents", label: dict.nav.agents },
    { href: "/admin", label: dict.nav.admin },
  ]

  return (
    <nav className="nav">
      <span className="nav-brand">ScrumBoard-AI</span>

      <div id="nav-links" className="nav-links" data-open={open ? "true" : undefined}>
        {links.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            className="nav-link"
            aria-current={pathname.startsWith(href) ? "page" : undefined}
            onClick={() => setOpen(false)}
          >
            {label}
          </Link>
        ))}
      </div>

      <div className="nav-right">
        <UserMenu />

        <button
          type="button"
          className="nav-toggle"
          data-testid="nav-toggle"
          aria-expanded={open}
          aria-controls="nav-links"
          aria-label={open ? dict.nav.closeMenu : dict.nav.openMenu}
          onClick={() => setOpen((v) => !v)}
        >
          <span aria-hidden="true">{open ? "✕" : "☰"}</span>
        </button>
      </div>
    </nav>
  )
}
