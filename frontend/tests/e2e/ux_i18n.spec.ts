import AxeBuilder from "@axe-core/playwright"
import { test, expect } from "./fixtures"

// SCRUM-097: toda la UI pasa a español por defecto (lang="es"), diccionario en
// frontend/src/lib/i18n.ts. Estos tests verifican el comportamiento real contra
// el stack corriendo, no contra el diccionario en sí.
//
// `page` ya llega autenticado (storageState compartido, ver global-setup.ts) — no
// hace falta loguearse acá: Better Auth limita sign-in a 3 cada 10s y ese balde se
// comparte con el resto de la suite de e2e.
const SEED_TICKET = "E2E-001" // scripts/seed-e2e.sql

test.describe("SCRUM-097 — i18n es/en", () => {
  test("html tiene lang=\"es\" y el Kanban muestra las columnas en español", async ({ page }) => {
    await page.goto("/board")

    const lang = await page.locator("html").getAttribute("lang")
    expect(lang).toBe("es")

    const labels = ["Por hacer", "En progreso", "En revisión", "Bloqueado", "Hecho"]
    for (const label of labels) {
      await expect(page.locator(".kanban-col-title", { hasText: label })).toBeVisible()
    }
  })

  test("el panel de detalle del ticket muestra sus etiquetas en español", async ({ page }) => {
    await page.goto("/board")

    const ticket = page.locator(`[data-testid="ticket-${SEED_TICKET}"]`)
    await expect(ticket).toBeVisible({ timeout: 15_000 })
    await ticket.click()

    const panel = page.locator('[data-testid="ticket-detail-panel"]')
    await expect(panel).toBeVisible()
    for (const label of [
      "Estado",
      "Responsable",
      "Estimación",
      "Criterios de aceptación",
      "Línea de tiempo",
      "Comentarios",
    ]) {
      await expect(panel.getByText(label, { exact: true })).toBeVisible()
    }
  })

  test("axe-core no reporta violaciones serias ni críticas en /login ni /board", async ({ page, browser }) => {
    // /login necesita un contexto SIN sesión (el default ya viene autenticado).
    const loginContext = await browser.newContext()
    const loginPage = await loginContext.newPage()
    await loginPage.goto("/login")
    const loginResults = await new AxeBuilder({ page: loginPage }).analyze()
    const loginSerious = loginResults.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    await loginContext.close()
    expect(loginSerious, JSON.stringify(loginSerious, null, 2)).toEqual([])

    await page.goto("/board")
    await expect(page.locator(`[data-testid="ticket-${SEED_TICKET}"]`)).toBeVisible({ timeout: 15_000 })

    const boardResults = await new AxeBuilder({ page }).analyze()
    const boardSerious = boardResults.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    expect(boardSerious, JSON.stringify(boardSerious, null, 2)).toEqual([])
  })
})
