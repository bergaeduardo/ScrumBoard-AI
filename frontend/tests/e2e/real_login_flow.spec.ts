import { test, expect, login } from "./fixtures"

// The Python API mounts its routes WITHOUT an /api prefix (/tickets, /agents...).
// The /api/* prefix only exists on the Next.js side (BFF routes and rewrites).
const API_URL = process.env.API_BASE_URL ?? "http://localhost:8000"
const SEED_TICKET = "E2E-001" // scripts/seed-e2e.sql

// Better Auth limita /sign-in y /sign-up al mismo balde: max 3 cada 10s (default
// de la librería). CI ya hace varios sign-in/sign-up por curl antes de que
// arranque Playwright (preflight + pre-warm + creación del usuario e2e); un
// login() de más acá dispara 429. Solo el primer test ejercita el login real
// por UI (es lo que prueba SCRUM-089); el segundo reutiliza esa misma sesión
// vía storageState en vez de loguearse de nuevo — no necesita re-probar el
// formulario de login, solo necesita estar autenticado para pedir un JWT.
let storageStatePath: string

// Pisa el storageState compartido por defecto (ver global-setup.ts / playwright.config.ts):
// este archivo es el único que necesita arrancar sin sesión, porque su propósito es
// probar el login real por UI.
test.use({ storageState: { cookies: [], origins: [] } })

test.describe.serial("real_login_flow — EdDSA JWT auth E2E sin mocks, sin E2E_SKIP_AUTH", () => {
  test("happy path: login → move ticket → API recibe JWT EdDSA", async ({ page, e2eUser }, testInfo) => {
    await login(page, e2eUser)

    // The board loads tickets through api-client → /api/auth/token → API.
    const ticket = page.locator(`[data-testid="ticket-${SEED_TICKET}"]`)
    const boardError = page.locator('main p[role="alert"]')
    await expect(ticket.or(boardError)).toBeVisible({ timeout: 15_000 })
    if (await boardError.isVisible()) {
      throw new Error(`board failed to load tickets: ${await boardError.textContent()}`)
    }

    const transitionReq = page.waitForRequest(
      (req) => req.url().includes(`/tickets/${SEED_TICKET}/transition`) && req.method() === "POST",
      { timeout: 15_000 },
    )

    // dnd-kit's PointerSensor needs >8 px of movement to activate and several
    // pointermove events to detect the drop target: Playwright's dragTo() emits
    // a single move, so the drag is done step by step.
    const target = page.locator('[data-testid="column-in_progress"]')
    const from = (await ticket.boundingBox())!
    const to = (await target.boundingBox())!
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
    await page.mouse.down()
    await page.mouse.move(from.x + from.width / 2 + 12, from.y + from.height / 2 + 12, { steps: 3 })
    await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 20 })
    await page.mouse.up()

    const req = await transitionReq
    const authHeader = req.headers()["authorization"] ?? ""
    expect(authHeader).toMatch(/^Bearer .+\..+\..+$/)
    const jwtHeader = JSON.parse(
      Buffer.from(authHeader.replace("Bearer ", "").split(".")[0], "base64url").toString(),
    )
    expect(jwtHeader.alg).toBe("EdDSA")

    const response = await req.response()
    expect(response?.status(), await response?.text()).toBeGreaterThanOrEqual(200)
    expect(response?.status()).toBeLessThan(300)

    // Confirm against the API itself (no BFF) that the state really changed.
    const apiCheck = await page.evaluate(
      async ({ url, id }) => {
        const tokenRes = await fetch("/api/auth/token", { credentials: "include" })
        if (!tokenRes.ok) return { status: -tokenRes.status, ticketStatus: null }
        const { token } = await tokenRes.json()
        const r = await fetch(`${url}/tickets/${id}`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        const body = r.ok ? await r.json() : null
        return { status: r.status, ticketStatus: body?.status ?? null }
      },
      { url: API_URL, id: SEED_TICKET },
    )
    expect(apiCheck.status).toBe(200)
    expect(apiCheck.ticketStatus).toBe("in_progress")

    storageStatePath = testInfo.outputPath("auth-state.json")
    await page.context().storageState({ path: storageStatePath })
  })

  test("JWT alterado en un byte → API responde 401", async ({ browser }) => {
    test.skip(!storageStatePath, "depende de la sesión del test anterior (describe.serial)")
    const context = await browser.newContext({ storageState: storageStatePath })
    const page = await context.newPage()
    // Carga una página real (no login()) para que el fetch de abajo corra con
    // las cookies de la sesión ya autenticada, sin un sign-in de más.
    await page.goto("/board")

    const jwtToken = await page.evaluate(async () => {
      const r = await fetch("/api/auth/token", { credentials: "include" })
      if (!r.ok) throw new Error(`/api/auth/token returned HTTP ${r.status}: ${await r.text()}`)
      const data = await r.json()
      if (!data.token) throw new Error(`/api/auth/token token is null: ${JSON.stringify(data)}`)
      return data.token as string
    })

    const [h, p, sig] = jwtToken.split(".")
    const tampered = `${h}.${p}.${sig[0] === "A" ? "B" : "A"}${sig.slice(1)}`

    const statuses = await page.evaluate(
      async ({ url, good, bad }) => {
        const call = async (t: string) =>
          (await fetch(`${url}/agents`, { headers: { Authorization: `Bearer ${t}` } })).status
        return { good: await call(good), bad: await call(bad) }
      },
      { url: API_URL, good: jwtToken, bad: tampered },
    )

    // Control: the untampered token must be accepted, otherwise a 401 on the
    // tampered one proves nothing.
    expect(statuses.good).not.toBe(401)
    expect(statuses.bad).toBe(401)

    await context.close()
  })
})
