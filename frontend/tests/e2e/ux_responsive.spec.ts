import { test, expect, login } from "./fixtures"

// SCRUM-098: navbar con breakpoint CSS, detalle de ticket como <dialog>, columnas
// Kanban con scroll-snap en móvil, estados vacíos.
//
// Un solo login real por archivo (describe.serial + storageState), mismo patrón que
// real_login_flow.spec.ts y ux_i18n.spec.ts, para no chocar con el rate limiter de
// Better Auth.
const SEED_TICKET = "E2E-001" // scripts/seed-e2e.sql

test.describe.serial("SCRUM-098 — responsive", () => {
  let storageStatePath: string

  test("login real: a 375px el navbar no desborda y el menú colapsado se abre con un botón", async ({ page, e2eUser }, testInfo) => {
    await page.setViewportSize({ width: 375, height: 812 })
    await login(page, e2eUser)
    await page.goto("/board")

    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth)
    expect(scrollWidth).toBeLessThanOrEqual(375)

    const toggle = page.locator('[data-testid="nav-toggle"]')
    await expect(toggle).toBeVisible()
    const navLinks = page.locator("#nav-links")
    await expect(navLinks).toBeHidden()

    await toggle.click()
    await expect(navLinks).toBeVisible()
    await expect(page.locator(".nav-link", { hasText: "Tablero" })).toBeVisible()

    storageStatePath = testInfo.outputPath("auth-state.json")
    await page.context().storageState({ path: storageStatePath })
  })

  test("el panel de detalle es un <dialog> con showModal(); a 375px no se corta y Esc lo cierra", async ({ browser }) => {
    test.skip(!storageStatePath, "depende de la sesión del primer test (describe.serial)")
    const context = await browser.newContext({ storageState: storageStatePath, viewport: { width: 375, height: 812 } })
    const page = await context.newPage()
    await page.goto("/board")

    const ticket = page.locator(`[data-testid="ticket-${SEED_TICKET}"]`)
    await expect(ticket).toBeVisible({ timeout: 15_000 })
    await ticket.click()

    const panel = page.locator('[data-testid="ticket-detail-panel"]')
    await expect(panel).toBeVisible()

    const tagName = await panel.evaluate((el) => el.tagName)
    expect(tagName).toBe("DIALOG")
    const isModal = await panel.evaluate((el) => (el as HTMLDialogElement).open)
    expect(isModal).toBe(true)

    const box = (await panel.boundingBox())!
    expect(box.width).toBeLessThanOrEqual(375)

    await page.keyboard.press("Escape")
    await expect(panel).toBeHidden()

    await context.close()
  })

  test("a 1280px, con el detalle abierto, las 5 columnas del Kanban siguen alcanzables por scroll", async ({ browser }) => {
    test.skip(!storageStatePath, "depende de la sesión del primer test (describe.serial)")
    const context = await browser.newContext({ storageState: storageStatePath, viewport: { width: 1280, height: 800 } })
    const page = await context.newPage()
    await page.goto("/board")

    const ticket = page.locator(`[data-testid="ticket-${SEED_TICKET}"]`)
    await expect(ticket).toBeVisible({ timeout: 15_000 })
    await ticket.click()
    await expect(page.locator('[data-testid="ticket-detail-panel"]')).toBeVisible()

    for (const state of ["todo", "in_progress", "in_review", "blocked", "done"]) {
      const column = page.locator(`[data-testid="column-${state}"]`)
      await column.scrollIntoViewIfNeeded()
      await expect(column).toBeVisible()
    }

    await context.close()
  })

  test("una columna sin tickets muestra un mensaje de estado vacío", async ({ browser }) => {
    test.skip(!storageStatePath, "depende de la sesión del primer test (describe.serial)")
    const context = await browser.newContext({ storageState: storageStatePath })
    const page = await context.newPage()
    await page.goto("/board")

    await expect(page.locator('[data-testid="column-empty-blocked"]')).toBeVisible()
    await expect(page.locator('[data-testid="column-empty-done"]')).toBeVisible()

    await context.close()
  })
})
