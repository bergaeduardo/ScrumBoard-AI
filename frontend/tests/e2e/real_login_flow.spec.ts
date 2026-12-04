import { test, expect } from "./fixtures"

test.describe("real_login_flow — EdDSA JWT auth E2E sin mocks, sin E2E_SKIP_AUTH", () => {
  test("happy path: login → move ticket → API recibe JWT EdDSA", async ({ page, e2eUser }) => {
    // Step 1: Login real
    await page.goto("/login")
    await page.locator('input[type="email"], input[name="email"]').fill(e2eUser.email)
    await page.locator('input[type="password"], input[name="password"]').fill(e2eUser.password)
    await page.locator('button[type="submit"]').click()
    await page.waitForURL("**/board", { timeout: 15_000 })

    // Step 2: Verificar que hay tickets en el board
    // Allow up to 25 s: cold CI runner needs time for JWKS key generation on
    // the first /api/auth/token call plus the board data round-trip.
    const ticket = page.locator('[data-testid^="ticket-"]').first()
    await expect(ticket).toBeVisible({ timeout: 25_000 })

    // Step 3: Interceptar la llamada a la API al mover el ticket
    const apiRequest = page.waitForRequest(
      (req) => req.url().includes("/transition") && req.method() === "POST",
      { timeout: 15_000 },
    )

    // Mover el ticket (drag & drop real)
    const target = page.locator('[data-testid="column-in_progress"]')
    await ticket.dragTo(target)

    const req = await apiRequest
    const authHeader = req.headers()["authorization"] ?? ""
    expect(authHeader).toMatch(/^Bearer .+/)

    // Verificar alg: EdDSA en el header del JWT
    const [headerB64] = authHeader.replace("Bearer ", "").split(".")
    const jwtHeader = JSON.parse(Buffer.from(headerB64, "base64url").toString())
    expect(jwtHeader.alg).toBe("EdDSA")

    // Verificar que la API respondió 2xx
    const response = await req.response()
    expect(response?.status()).toBeGreaterThanOrEqual(200)
    expect(response?.status()).toBeLessThan(300)

    // Verificar estado del ticket consultando la API directamente.
    // [data-auth-token] DOM element was never added to the board page;
    // the correct way to retrieve the EdDSA JWT in the browser is via
    // the Better Auth /api/auth/token endpoint (same as api-client.ts).
    const apiUrl = process.env.API_BASE_URL ?? "http://localhost:8000"
    const statusResp = await page.evaluate(async (url) => {
      const tokenRes = await fetch("/api/auth/token", { credentials: "include" })
      const { token } = tokenRes.ok ? await tokenRes.json() : { token: "" }
      const r = await fetch(`${url}/api/tickets?status=in_progress`, {
        headers: { Authorization: token ? `Bearer ${token}` : "" },
      })
      return r.status
    }, apiUrl)
    expect(statusResp).toBe(200)
  })

  test("JWT alterado en un byte → API responde 401", async ({ page, e2eUser }) => {
    // Login real
    await page.goto("/login")
    await page.locator('input[type="email"], input[name="email"]').fill(e2eUser.email)
    await page.locator('input[type="password"], input[name="password"]').fill(e2eUser.password)
    await page.locator('button[type="submit"]').click()
    await page.waitForURL("**/board", { timeout: 15_000 })

    // Obtener el JWT real de la sesión y alterarlo en un byte
    const jwtToken = await page.evaluate(async () => {
      // El JWT está disponible en la sesión de Better Auth.
      // credentials:"include" is explicit so the httpOnly session cookie is
      // always forwarded even if the browser's default policy is restricted.
      const r = await fetch("/api/auth/token", { credentials: "include" })
      if (!r.ok) throw new Error(`/api/auth/token returned HTTP ${r.status}`)
      const data = await r.json()
      if (!data.token) throw new Error(`/api/auth/token token is null: ${JSON.stringify(data)}`)
      return data.token as string
    })
    const parts = (jwtToken as string).split(".")
    // Alterar el primer byte de la firma
    const tamperedSig = "X" + parts[2].slice(1)
    const tamperedJwt = `${parts[0]}.${parts[1]}.${tamperedSig}`

    // Llamar a la API con el JWT alterado
    const apiUrl = process.env.API_BASE_URL ?? "http://localhost:8000"
    const resp = await page.evaluate(async ({ url, token }) => {
      const r = await fetch(`${url}/api/agents`, {
        headers: { Authorization: `Bearer ${token}` }
      })
      return r.status
    }, { url: apiUrl, token: tamperedJwt })

    expect(resp).toBe(401)
  })
})
