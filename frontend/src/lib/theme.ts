"use client"
import { useEffect, useState } from "react"

export type ThemeChoice = "light" | "dark" | "system"

const STORAGE_KEY = "theme"

// Kept in sync with the inline bootstrap script in layout.tsx — same logic,
// duplicated on purpose because that one must run as raw text before hydration.
export function applyTheme(choice: ThemeChoice) {
  const root = document.documentElement
  if (choice === "system") {
    root.removeAttribute("data-theme")
  } else {
    root.setAttribute("data-theme", choice)
  }
  const meta = document.querySelector('meta[name="color-scheme"]')
  if (meta) meta.setAttribute("content", choice === "system" ? "light dark" : choice)
}

export function useTheme() {
  const [theme, setThemeState] = useState<ThemeChoice>("system")

  useEffect(() => {
    const stored = (localStorage.getItem(STORAGE_KEY) as ThemeChoice | null) ?? "system"
    setThemeState(stored)
  }, [])

  function setTheme(choice: ThemeChoice) {
    localStorage.setItem(STORAGE_KEY, choice)
    applyTheme(choice)
    setThemeState(choice)
  }

  return { theme, setTheme }
}
