import AxeBuilder from "@axe-core/playwright"
import { Client } from "pg"
import { test, expect } from "./fixtures"

// SCRUM-104: panel de ticket editable para el humano (Estimate/Assignee,
// desbloquear, cancelar, criterios solo en todo/in_progress). `page` ya llega
// autenticado (storageState compartido, ver global-setup.ts).
const API_URL = process.env.API_BASE_URL ?? "http://localhost:8000"
const DB_URL = process.env.E2E_DB_URL ?? "postgresql://scrumboard:scrumboard_pass@localhost:5433/scrumboard"

async function getRealApiToken(page: import("@playwright/test").Page): Promise<string> {
  const res = await page.evaluate(async () => {
    const r = await fetch("/api/auth/token", { credentials: "include" })
    return r.json()
  })
  return res.token as string
}

async function createTicketViaApi(page: import("@playwright/test").Page, id: string): Promise<void> {
  const token = await getRealApiToken(page)
  const res = await page.evaluate(
    async ({ url, id, tok }) => {
      const r = await fetch(`${url}/tickets`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}`, "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ id, type: "story", title: `${id} test`, files_touched: [] }),
      })
      return r.status
    },
    { url: API_URL, id, tok: token },
  )
  expect(res).toBe(201)
}

// Setup directo en Postgres para llevar un ticket a in_review sin pasar por un
// agente real (crear agentes requiere un token admin que un humano no tiene —
// esto solo prepara el estado previo, no es lo que el test verifica).
async function setTicketStatus(ticketId: string, status: string): Promise<void> {
  const client = new Client({ connectionString: DB_URL })
  await client.connect()
  try {
    await client.query("UPDATE tickets SET status = $1 WHERE id = $2", [status, ticketId])
  } finally {
    await client.end()
  }
}

async function cleanupTicket(ticketId: string): Promise<void> {
  const client = new Client({ connectionString: DB_URL })
  await client.connect()
  try {
    await client.query("DELETE FROM events WHERE ticket_id = $1", [ticketId])
    await client.query("DELETE FROM acceptance_criteria WHERE ticket_id = $1", [ticketId])
    await client.query("DELETE FROM tickets WHERE id = $1", [ticketId])
  } finally {
    await client.end()
  }
}

// El selector de Assignee del panel solo ofrece agentes reales (evita el 422 de
// "Agent does not exist" que agrega este mismo ticket); crear un agente requiere un
// token admin que un humano no tiene, así que el agente de prueba se crea
// directo en Postgres — no es lo que el test verifica.
async function createTestAgent(name: string): Promise<number> {
  const client = new Client({ connectionString: DB_URL })
  await client.connect()
  try {
    const res = await client.query("INSERT INTO agents (name, role_scrum) VALUES ($1, 'dev') RETURNING id", [name])
    return res.rows[0].id as number
  } finally {
    await client.end()
  }
}

async function cleanupAgent(agentId: number): Promise<void> {
  const client = new Client({ connectionString: DB_URL })
  await client.connect()
  try {
    await client.query("DELETE FROM agents WHERE id = $1", [agentId])
  } finally {
    await client.end()
  }
}

test.describe("SCRUM-104 — panel de ticket editable", () => {
  test("un humano edita Estimate y Assignee desde la UI; el cambio persiste y escribe un Event", async ({ page }) => {
    const ticketId = `SCRUM104-${Date.now()}`
    const agentId = await createTestAgent(`scrum104-agent-${Date.now()}`)
    await page.goto("/board")
    await createTicketViaApi(page, ticketId)

    await page.reload()
    const ticket = page.locator(`[data-testid="ticket-${ticketId}"]`)
    await expect(ticket).toBeVisible({ timeout: 15_000 })
    await ticket.click()

    const panel = page.locator('[data-testid="ticket-detail-panel"]')
    await expect(panel).toBeVisible()

    await page.locator('[data-testid="detail-estimate-input"]').fill("5")
    await page.locator('[data-testid="detail-assignee-select"]').selectOption(String(agentId))
    await page.locator('[data-testid="save-fields-btn"]').click()

    await expect(page.locator('[data-testid="detail-estimate-input"]')).toHaveValue("5")

    const token = await getRealApiToken(page)
    const apiRes = await page.evaluate(
      async ({ url, id, tok }) => {
        const r = await fetch(`${url}/tickets/${id}`, { headers: { Authorization: `Bearer ${tok}` } })
        return { status: r.status, body: await r.json() }
      },
      { url: API_URL, id: ticketId, tok: token },
    )
    expect(apiRes.status).toBe(200)
    expect(apiRes.body.estimate).toBe("5")
    expect(apiRes.body.assignee_id).toBe(agentId)

    const eventsRes = await page.evaluate(
      async ({ url, id, tok }) => {
        const r = await fetch(`${url}/tickets/${id}/events`, { headers: { Authorization: `Bearer ${tok}` } })
        return r.json()
      },
      { url: API_URL, id: ticketId, tok: token },
    )
    const editEvents = eventsRes.filter((e: { type: string }) => e.type === "ticket.human_edited")
    expect(editEvents.length, JSON.stringify(eventsRes)).toBeGreaterThan(0)

    await cleanupTicket(ticketId)
    await cleanupAgent(agentId)
  })

  test("el editor de Acceptance Criteria está habilitado en todo/in_progress y deshabilitado desde in_review en adelante", async ({ page }) => {
    const todoId = `SCRUM104-${Date.now()}-todo`
    await page.goto("/board")
    await createTicketViaApi(page, todoId)
    await page.reload()
    await page.locator(`[data-testid="ticket-${todoId}"]`).click()
    await expect(page.locator('[data-testid="ticket-detail-panel"]')).toBeVisible()
    await expect(page.locator('[data-testid="add-criterion-btn"]')).toBeEnabled()
    await expect(page.locator('[data-testid="new-criterion-description"]')).toBeEnabled()
    await page.locator('[data-testid="close-detail"]').click()

    const reviewId = `SCRUM104-${Date.now()}-review`
    await createTicketViaApi(page, reviewId)
    await setTicketStatus(reviewId, "in_review")

    await page.goto("/board")
    await page.reload()
    await page.locator(`[data-testid="ticket-${reviewId}"]`).click()
    await expect(page.locator('[data-testid="ticket-detail-panel"]')).toBeVisible()
    await expect(page.locator('[data-testid="add-criterion-btn"]')).toBeDisabled()
    await expect(page.locator('[data-testid="new-criterion-description"]')).toBeDisabled()

    await cleanupTicket(todoId)
    await cleanupTicket(reviewId)
  })

  test("axe-core no reporta violaciones serias ni críticas con el panel de ticket editable abierto", async ({ page }) => {
    const ticketId = `SCRUM104-${Date.now()}-axe`
    await page.goto("/board")
    await createTicketViaApi(page, ticketId)

    await page.reload()
    await page.locator(`[data-testid="ticket-${ticketId}"]`).click()
    await expect(page.locator('[data-testid="ticket-detail-panel"]')).toBeVisible()

    const results = await new AxeBuilder({ page }).analyze()
    const serious = results.violations.filter(
      (v) => v.impact === "serious" || v.impact === "critical",
    )
    expect(serious, JSON.stringify(serious, null, 2)).toEqual([])

    await cleanupTicket(ticketId)
  })
})
