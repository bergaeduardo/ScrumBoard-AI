import { test, expect } from "./fixtures"

// SCRUM-101/102/103: campos nuevos en el modal de "Nuevo ticket" (descripción,
// prioridad, crear sprint inline). `page` ya llega autenticado (storageState
// compartido, ver global-setup.ts) — no hace falta loguearse acá.
const API_URL = process.env.API_BASE_URL ?? "http://localhost:8000"

async function getRealApiToken(page: import("@playwright/test").Page): Promise<string> {
  const res = await page.evaluate(async () => {
    const r = await fetch("/api/auth/token", { credentials: "include" })
    return r.json()
  })
  return res.token as string
}

test.describe("SCRUM-101 — campo Descripción en ticket nuevo", () => {
  test("un ticket creado con texto en Descripción persiste ese valor en body (verificado contra la API real)", async ({ page }) => {
    await page.goto("/board")

    await page.locator('[data-testid="new-ticket-btn"]').click()
    await expect(page.locator('[data-testid="new-ticket-modal"]')).toBeVisible()

    const title = `SCRUM-101 test ${Date.now()}`
    const description = `Descripción de prueba ${Date.now()}`
    await page.locator('[data-testid="ticket-title-input"]').fill(title)
    await page.locator('[data-testid="ticket-description-input"]').fill(description)

    const createReq = page.waitForResponse(
      (r) => r.url().includes("/api/tickets") && r.request().method() === "POST",
    )
    await page.locator('[data-testid="submit-ticket-btn"]').click()
    const createRes = await createReq
    const created = await createRes.json()

    const token = await getRealApiToken(page)
    const apiRes = await page.evaluate(
      async ({ url, id, tok }) => {
        const r = await fetch(`${url}/tickets/${id}`, { headers: { Authorization: `Bearer ${tok}` } })
        return { status: r.status, body: await r.json() }
      },
      { url: API_URL, id: created.id, tok: token },
    )
    expect(apiRes.status).toBe(200)
    expect(apiRes.body.body).toBe(description)
  })
})

test.describe("SCRUM-102 — prioridad al crear ticket", () => {
  test("Prioridad se muestra como 4 radio buttons y el valor elegido se envía en el payload", async ({ page }) => {
    await page.goto("/board")

    await page.locator('[data-testid="new-ticket-btn"]').click()
    await expect(page.locator('[data-testid="new-ticket-modal"]')).toBeVisible()

    for (const value of ["low", "medium", "high", "urgent"]) {
      const radio = page.locator(`[data-testid="ticket-priority-${value}"]`)
      await expect(radio).toHaveAttribute("type", "radio")
    }

    await page.locator('[data-testid="ticket-title-input"]').fill(`SCRUM-102 test ${Date.now()}`)
    await page.locator('[data-testid="ticket-priority-urgent"]').check()

    const createReqPromise = page.waitForRequest(
      (r) => r.url().includes("/api/tickets") && r.method() === "POST",
    )
    await page.locator('[data-testid="submit-ticket-btn"]').click()
    const req = await createReqPromise
    expect(req.postDataJSON().priority).toBe("urgent")

    const res = await req.response()
    const created = await res!.json()
    expect(created.priority).toBe("urgent")
  })
})
