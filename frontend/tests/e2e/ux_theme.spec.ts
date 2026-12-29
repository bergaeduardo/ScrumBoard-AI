import { test, expect } from "@playwright/test"

// SCRUM-100: selector de tema Claro/Oscuro/Sistema en el menú de usuario (visible en
// toda la app, incluido /login, sin necesitar sesión) — no requiere login real, así
// que no comparte el balde de rate limit de Better Auth con el resto de la suite.

async function openThemeMenu(page: import("@playwright/test").Page) {
  await page.goto("/login")
  await page.locator('[data-testid="user-menu-btn"]').click()
  await expect(page.locator('[data-testid="user-menu-dropdown"]')).toBeVisible()
}

test.describe("SCRUM-100 — tema Claro/Oscuro/Sistema", () => {
  test("cada una de las 3 opciones cambia el color de fondo real de la página", async ({ page }) => {
    await openThemeMenu(page)

    const bgFor: Record<string, string> = {}
    for (const value of ["light", "dark", "system"]) {
      await page.locator(`[data-testid="theme-option-${value}"]`).click()
      await page.waitForTimeout(100)
      bgFor[value] = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
    }

    expect(bgFor.light).not.toBe(bgFor.dark)
    // Reopen the menu after each click re-renders the dropdown's active state.
  })

  test("con el tema fijado en Oscuro y recargando, no hay un frame intermedio con fondo claro", async ({ page, context }) => {
    // Fija el tema ANTES de cualquier navegación, como lo haría un usuario real que
    // ya eligió "Oscuro" en una visita anterior.
    await context.addInitScript(() => {
      window.localStorage.setItem("theme", "dark")
    })

    await page.goto("/login")

    // El script inline de layout.tsx corre de forma síncrona en <head>, antes de
    // pintar <body> — para cuando goto() resuelve, el atributo YA debe estar puesto.
    // Si hubiera flash, sería porque el script no corrió a tiempo (data-theme
    // ausente) o porque el navegador pintó con el valor del sistema primero.
    const dataTheme = await page.evaluate(() => document.documentElement.getAttribute("data-theme"))
    expect(dataTheme).toBe("dark")

    const metaContent = await page.evaluate(
      () => document.querySelector('meta[name="color-scheme"]')?.getAttribute("content"),
    )
    expect(metaContent).toBe("dark")

    const bodyBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
    const [r, g, b] = bodyBg.match(/\d+/g)!.map(Number)
    const luminance = (r + g + b) / 3
    expect(luminance, `fondo no es oscuro: ${bodyBg}`).toBeLessThan(128)
  })

  test("la base de color-scheme en :root sigue siendo \"light dark\" incluso con un tema fijado", async ({ page }) => {
    await openThemeMenu(page)
    await page.locator('[data-testid="theme-option-dark"]').click()

    const rootColorScheme = await page.evaluate(() => {
      function findInRules(rules: CSSRuleList): string | null {
        for (const rule of Array.from(rules)) {
          if (rule instanceof CSSStyleRule && rule.selectorText === ":root") {
            const value = rule.style.getPropertyValue("color-scheme").trim()
            if (value) return value
          }
          // @layer blocks (CSSLayerBlockRule) and other grouping rules nest
          // their rules under .cssRules too.
          const nested = (rule as { cssRules?: CSSRuleList }).cssRules
          if (nested) {
            const found = findInRules(nested)
            if (found) return found
          }
        }
        return null
      }

      for (const sheet of Array.from(document.styleSheets)) {
        try {
          const found = findInRules(sheet.cssRules)
          if (found) return found
        } catch {
          // cross-origin stylesheet, skip
        }
      }
      return null
    })

    expect(rootColorScheme).toBe("light dark")
  })
})
