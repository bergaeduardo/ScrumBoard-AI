import { test, expect } from "./fixtures"

// SCRUM-098: navbar con breakpoint CSS, detalle de ticket como <dialog>, columnas
// Kanban con scroll-snap en móvil, estados vacíos.
//
// `page`/`browser.newContext()` reutilizan el storageState compartido (ver
// global-setup.ts) — ninguno de estos tests necesita loguearse por su cuenta.
const SEED_TICKET = "E2E-001" // scripts/seed-e2e.sql
const SHARED_STORAGE_STATE = "./tests/e2e/.auth/shared-user.json"

test.describe("SCRUM-098 — responsive", () => {
  test("a 375px el navbar no desborda y el menú colapsado se abre con un botón", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 })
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
  })

  test("el panel de detalle es un <dialog> con showModal(); a 375px no se corta y Esc lo cierra", async ({ browser }) => {
    const context = await browser.newContext({ storageState: SHARED_STORAGE_STATE, viewport: { width: 375, height: 812 } })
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
    const context = await browser.newContext({ storageState: SHARED_STORAGE_STATE, viewport: { width: 1280, height: 800 } })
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

  test("una columna sin tickets muestra un mensaje de estado vacío", async ({ page }) => {
    await page.goto("/board")

    await expect(page.locator('[data-testid="column-empty-blocked"]')).toBeVisible()
    await expect(page.locator('[data-testid="column-empty-done"]')).toBeVisible()
  })
})
