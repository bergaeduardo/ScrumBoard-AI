import AxeBuilder from "@axe-core/playwright"
import { test, expect, login } from "./fixtures"

// SCRUM-097: toda la UI pasa a español por defecto (lang="es"), diccionario en
// frontend/src/lib/i18n.ts. Estos tests verifican el comportamiento real contra
// el stack corriendo (login real, DOM real), no contra el diccionario en sí.
//
// Un solo login real por archivo (describe.serial + storageState), igual que
// real_login_flow.spec.ts: Better Auth limita /sign-in a 3 cada 10s y ese balde
// se comparte con el resto de la suite de e2e.
const SEED_TICKET = "E2E-001" // scripts/seed-e2e.sql

test.describe.serial("SCRUM-097 — i18n es/en", () => {
  let storageStatePath: string

  test("login real: html tiene lang=\"es\" y el Kanban muestra las columnas en español", async ({ page, e2eUser }, testInfo) => {
    await login(page, e2eUser)
    await page.goto("/board")

    const lang = await page.locator("html").getAttribute("lang")
    expect(lang).toBe("es")

    const labels = ["Por hacer", "En progreso", "En revisión", "Bloqueado", "Hecho"]
    for (const label of labels) {
      await expect(page.locator(".kanban-col-title", { hasText: label })).toBeVisible()
    }

    storageStatePath = testInfo.outputPath("auth-state.json")
    await page.context().storageState({ path: storageStatePath })
  })

  test("el panel de detalle del ticket muestra sus etiquetas en español", async ({ browser }) => {
    test.skip(!storageStatePath, "depende de la sesión del primer test (describe.serial)")
    const context = await browser.newContext({ storageState: storageStatePath })
    const page = await context.newPage()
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

    await context.close()
  })

  test("axe-core no reporta violaciones serias ni críticas en /login ni /board", async ({ browser }) => {
    const loginContext = await browser.newContext()
    const loginPage = await loginContext.newPage()
    await loginPage.goto("/login")
    const loginResults = await new AxeBuilder({ page: loginPage }).analyze()
    const loginSerious = loginResults.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    await loginContext.close()
    expect(loginSerious, JSON.stringify(loginSerious, null, 2)).toEqual([])

    test.skip(!storageStatePath, "depende de la sesión del primer test (describe.serial)")
    const boardContext = await browser.newContext({ storageState: storageStatePath })
    const boardPage = await boardContext.newPage()
    await boardPage.goto("/board")
    await expect(boardPage.locator(`[data-testid="ticket-${SEED_TICKET}"]`)).toBeVisible({ timeout: 15_000 })

    const boardResults = await new AxeBuilder({ page: boardPage }).analyze()
    const boardSerious = boardResults.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    await boardContext.close()
    expect(boardSerious, JSON.stringify(boardSerious, null, 2)).toEqual([])
  })
})
