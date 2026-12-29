import AxeBuilder from "@axe-core/playwright"
import { test, expect, login } from "./fixtures"

// SCRUM-099: menú de usuario en el navbar con "Cerrar sesión" real (sesión termina
// de verdad, no solo visualmente — router.push cacheado fue exactamente el bug de
// SCRUM-089).
test.describe("SCRUM-099 — menú de usuario / logout", () => {
  test("el menú de usuario abre con 'Cerrar sesión'; al elegirlo la sesión termina de verdad", async ({ page, e2eUser }) => {
    await login(page, e2eUser)
    await page.goto("/board")

    const menuBtn = page.locator('[data-testid="user-menu-btn"]')
    await expect(menuBtn).toBeVisible()
    await menuBtn.click()

    const dropdown = page.locator('[data-testid="user-menu-dropdown"]')
    await expect(dropdown).toBeVisible()
    const signOutBtn = page.locator('[data-testid="sign-out-btn"]')
    await expect(signOutBtn).toHaveText(/Cerrar sesión/)

    await signOutBtn.click()
    await page.waitForURL("**/login", { timeout: 15_000 })

    // Visita directa a /board tras cerrar sesión: debe redirigir a /login, no
    // quedarse en /board visualmente cerrado.
    await page.goto("/board")
    await page.waitForURL("**/login", { timeout: 15_000 })
  })

  test("axe-core no reporta violaciones serias ni críticas con el menú de usuario abierto", async ({ page, e2eUser }) => {
    await login(page, e2eUser)
    await page.goto("/board")

    await page.locator('[data-testid="user-menu-btn"]').click()
    await expect(page.locator('[data-testid="user-menu-dropdown"]')).toBeVisible()

    const results = await new AxeBuilder({ page }).analyze()
    const serious = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    expect(serious, JSON.stringify(serious, null, 2)).toEqual([])
  })
})
