"use client"
import { useState } from "react"
import { authClient } from "@/src/lib/auth-client"
import { dict } from "@/src/lib/i18n"
import { useTheme, type ThemeChoice } from "@/src/lib/theme"

const THEME_OPTIONS: { value: ThemeChoice; labelKey: "themeLight" | "themeDark" | "themeSystem" }[] = [
  { value: "light", labelKey: "themeLight" },
  { value: "dark", labelKey: "themeDark" },
  { value: "system", labelKey: "themeSystem" },
]

export function UserMenu() {
  const [open, setOpen] = useState(false)
  const { data } = authClient.useSession()
  const name = data?.user?.name ?? data?.user?.email ?? ""
  const { theme, setTheme } = useTheme()

  async function handleSignOut() {
    setOpen(false)
    await authClient.signOut()
    window.location.href = "/login"
  }

  return (
    <div style={{ position: "relative" }}>
      <button
        type="button"
        data-testid="user-menu-btn"
        className="user-menu-btn"
        aria-label={name ? undefined : dict.userMenu.openLabel}
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="user-menu-avatar" aria-hidden="true">
          {name ? name.charAt(0).toUpperCase() : "?"}
        </span>
        {name && <span className="user-menu-name">{name}</span>}
      </button>

      {open && (
        <div
          data-testid="user-menu-dropdown"
          className="user-menu-dropdown"
          role="menu"
        >
          <div className="user-menu-section-label">{dict.userMenu.themeLabel}</div>
          <div className="user-menu-theme-group" role="group" aria-label={dict.userMenu.themeLabel}>
            {THEME_OPTIONS.map(({ value, labelKey }) => (
              <button
                key={value}
                type="button"
                data-testid={`theme-option-${value}`}
                role="menuitemradio"
                aria-checked={theme === value}
                className="user-menu-theme-option"
                data-active={theme === value ? "true" : undefined}
                onClick={() => setTheme(value)}
              >
                {dict.userMenu[labelKey]}
              </button>
            ))}
          </div>

          <button
            type="button"
            data-testid="sign-out-btn"
            role="menuitem"
            className="user-menu-item"
            onClick={handleSignOut}
          >
            {dict.userMenu.signOut}
          </button>
        </div>
      )}
    </div>
  )
}
