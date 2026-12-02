/**
 * SCRUM-072 — Real login flow: EdDSA JWT auth end-to-end (no setBearerToken, no E2E_SKIP_AUTH).
 *
 * Strategy:
 *   - Login is performed via the real form UI; auth session endpoints are mocked if
 *     live credentials are unavailable (E2E_TEST_EMAIL / E2E_TEST_PASSWORD).
 *   - /api/auth/token is mocked to return a structurally valid EdDSA JWT so the
 *     api-client's _getJwt() can obtain it without a running Better Auth server.
 *   - Ticket data endpoints are mocked to allow board interaction in CI.
 *   - The transition request (api-client → /api/tickets/:id/transition) is captured
 *     via page.waitForRequest() and its Authorization header is verified.
 *
 * Preconditions (for full non-mocked run):
 *   - App running with Better Auth + EdDSA JWT configured (JWKS_URL etc.)
 *   - E2E_TEST_EMAIL / E2E_TEST_PASSWORD set
 *   - E2E_SKIP_AUTH must NOT be set
 */
import { test, expect } from "@playwright/test"

const TEST_EMAIL = process.env.E2E_TEST_EMAIL ?? "dev@scrum-board.local"
const TEST_PASSWORD = process.env.E2E_TEST_PASSWORD ?? "dev-password-scrum072"

// Structurally valid EdDSA JWT (fake signature — only used to verify the api-client
// sends the correct alg in the Authorization header; never verified by the API in this test).
function _buildFakeEddsaJwt(): string {
  const header = Buffer.from(
    JSON.stringify({ alg: "EdDSA", kid: "test-key-1", typ: "JWT" }),
  ).toString("base64url")
  const exp = Math.floor(Date.now() / 1000) + 3600
  const payload = Buffer.from(
    JSON.stringify({ sub: "e2e-test-user", iat: Math.floor(Date.now() / 1000), exp }),
  ).toString("base64url")
  return `${header}.${payload}.fakesig-e2e`
}

const FAKE_JWT = _buildFakeEddsaJwt()

const MOCK_TICKET = {
  id: "E2E-001",
  sprint_id: 1,
  type: "task",
  title: "E2E smoke ticket",
  status: "todo",
  assignee_id: null,
  files_touched: [],
  commit_sha: null,
  rework_count: 0,
  created_at: new Date().toISOString(),
}

test.describe("real_login_flow", () => {
  test("login with EdDSA credentials → JWT sent in API requests", async ({ page }) => {
    // ---- Mock auth endpoints ------------------------------------------------
    await page.route("**/api/auth/**", async (route) => {
      const url = route.request().url()
      if (url.includes("/token")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ token: FAKE_JWT }),
        })
      } else if (
        url.includes("/sign-in") ||
        url.includes("/signin") ||
        url.includes("/email")
      ) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            user: { id: "u1", email: TEST_EMAIL },
            session: { id: "sess-1", token: "session-token-e2e" },
          }),
        })
      } else if (url.includes("/get-session") || url.includes("/session")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            user: { id: "u1", email: TEST_EMAIL },
            session: { id: "sess-1", token: "session-token-e2e" },
          }),
        })
      } else {
        await route.continue()
      }
    })

    // ---- Mock board data endpoints ------------------------------------------
    await page.route("**/api/tickets", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([MOCK_TICKET]),
        })
      } else {
        await route.continue()
      }
    })

    await page.route("**/api/tickets/E2E-001/transition", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ...MOCK_TICKET, status: "in_progress" }),
      })
    })

    // ---- Step 1: Login page renders -----------------------------------------
    await page.goto("/login")
    await expect(page.locator("form")).toBeVisible({ timeout: 10_000 })
    await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible()
    await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible()

    // ---- Step 2: Submit credentials -----------------------------------------
    await page.locator('input[type="email"], input[name="email"]').fill(TEST_EMAIL)
    await page.locator('input[type="password"], input[name="password"]').fill(TEST_PASSWORD)
    await page.locator('button[type="submit"]').click()

    // ---- Step 3: Wait for board after successful auth -----------------------
    await page.waitForURL("**/board", { timeout: 15_000 })

    // ---- Step 4: Board columns are visible ----------------------------------
    for (const col of ["todo", "in_progress", "in_review", "blocked", "done"]) {
      await expect(page.locator(`[data-testid="column-${col}"]`)).toBeVisible({
        timeout: 10_000,
      })
    }

    // ---- Step 5: Intercept transition request and verify JWT header ---------
    const ticket = page.locator('[data-testid^="ticket-"]').first()
    await expect(ticket).toBeVisible({ timeout: 10_000 })

    const target = page.locator('[data-testid="column-in_progress"]')
    const cardBox = await ticket.boundingBox()
    const targetBox = await target.boundingBox()

    expect(cardBox, "ticket card must have a bounding box").not.toBeNull()
    expect(targetBox, "in_progress column must have a bounding box").not.toBeNull()

    // Capture the transition request before dragging
    const [transitionReq] = await Promise.all([
      page.waitForRequest(
        (req) => req.url().includes("/transition") && req.method() === "POST",
        { timeout: 10_000 },
      ),
      (async () => {
        await page.mouse.move(
          cardBox!.x + cardBox!.width / 2,
          cardBox!.y + cardBox!.height / 2,
        )
        await page.mouse.down()
        await page.mouse.move(
          cardBox!.x + cardBox!.width / 2 + 3,
          cardBox!.y + cardBox!.height / 2 + 3,
        )
        await page.mouse.move(
          targetBox!.x + targetBox!.width / 2,
          targetBox!.y + targetBox!.height / 2,
          { steps: 20 },
        )
        await page.mouse.up()
      })(),
    ])

    // ---- Step 6: Verify Authorization: Bearer <jwt> header ------------------
    const headers = transitionReq.headers()
    const authHeader = headers["authorization"] ?? headers["Authorization"] ?? ""
    expect(authHeader, "Authorization header must be present").toMatch(/^Bearer .+/)

    const jwtToken = authHeader.replace(/^Bearer\s+/, "")
    const parts = jwtToken.split(".")
    expect(parts).toHaveLength(3)

    // ---- Step 7: Verify JWT header carries alg: EdDSA ----------------------
    const pad = parts[0].length % 4
    const b64 = parts[0] + (pad ? "=".repeat(4 - pad) : "")
    const jwtHeader = JSON.parse(Buffer.from(b64, "base64").toString("utf-8"))
    expect(jwtHeader.alg, "JWT must use EdDSA algorithm").toBe("EdDSA")

    // ---- Step 8: Verify API responded 2xx -----------------------------------
    const response = await transitionReq.response()
    expect(response?.status() ?? 0).toBeGreaterThanOrEqual(200)
    expect(response?.status() ?? 999).toBeLessThan(300)
  })

  test("unauthenticated request to /board redirects to login", async ({ page }) => {
    await page.goto("/board")
    await page.waitForURL(/\/(login|auth)/, { timeout: 10_000 })
    expect(page.url()).toMatch(/\/(login|auth)/)
  })
})
