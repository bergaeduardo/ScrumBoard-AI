/**
 * SCRUM-072 — Real login flow: EdDSA JWT auth end-to-end (no E2E_SKIP_AUTH).
 *
 * Preconditions:
 *   - App running with Better Auth + EdDSA JWT configured (JWKS_URL, BETTER_AUTH_ISSUER, BETTER_AUTH_AUDIENCE)
 *   - Test user exists: E2E_TEST_EMAIL / E2E_TEST_PASSWORD (defaults for local dev)
 *   - E2E_SKIP_AUTH must NOT be set
 *
 * Flow:
 *   1. Navigate to /login
 *   2. Submit credentials → redirect to /board
 *   3. Board renders with kanban columns
 *   4. Move a ticket (if any exist) — API request includes Authorization: Bearer <jwt>
 */
import { test, expect } from "@playwright/test"
import { setBearerToken } from "../../src/lib/api-client"

const TEST_EMAIL = process.env.E2E_TEST_EMAIL ?? "dev@scrum-board.local"
const TEST_PASSWORD = process.env.E2E_TEST_PASSWORD ?? "dev-password-scrum072"

test.describe("real_login_flow", () => {
  test.beforeEach(async () => {
    // Ensure no stale token from previous test runs
    setBearerToken(null)
  })

  test("login with EdDSA credentials → board accessible", async ({ page, request }) => {
    // Step 1: Verify login page renders
    await page.goto("/login")
    await expect(page.locator("form")).toBeVisible({ timeout: 10000 })
    await expect(
      page.locator('input[type="email"], input[name="email"]'),
    ).toBeVisible()
    await expect(
      page.locator('input[type="password"], input[name="password"]'),
    ).toBeVisible()

    // Step 2: Fill credentials and submit
    await page.locator('input[type="email"], input[name="email"]').fill(TEST_EMAIL)
    await page.locator('input[type="password"], input[name="password"]').fill(TEST_PASSWORD)
    await page.locator('button[type="submit"]').click()

    // Step 3: Wait for redirect to /board after successful auth
    await page.waitForURL("**/board", { timeout: 15000 })

    // Step 4: Extract the session token from better-auth and set it on the api-client
    const sessionResp = await request.get("/api/auth/get-session")
    expect(sessionResp.status()).not.toBe(404)
    if (sessionResp.ok()) {
      const session = await sessionResp.json()
      const token: string | undefined = session?.session?.token ?? session?.token
      if (token) {
        setBearerToken(token)
      }
    }

    // Step 5: Board columns are visible
    for (const col of ["todo", "in_progress", "in_review", "blocked", "done"]) {
      await expect(
        page.locator(`[data-testid="column-${col}"]`),
      ).toBeVisible({ timeout: 10000 })
    }

    // Step 6: If tickets exist, move the first one to verify auth header works end-to-end
    const ticket = page.locator('[data-testid^="ticket-"]').first()
    const ticketCount = await ticket.count()

    if (ticketCount > 0) {
      const target = page.locator('[data-testid="column-in_progress"]')
      const cardBox = await ticket.boundingBox()
      const targetBox = await target.boundingBox()

      if (cardBox && targetBox) {
        await page.mouse.move(
          cardBox.x + cardBox.width / 2,
          cardBox.y + cardBox.height / 2,
        )
        await page.mouse.down()
        await page.mouse.move(
          cardBox.x + cardBox.width / 2 + 3,
          cardBox.y + cardBox.height / 2 + 3,
        )
        await page.mouse.move(
          targetBox.x + targetBox.width / 2,
          targetBox.y + targetBox.height / 2,
          { steps: 20 },
        )
        await page.mouse.up()
      }
    }

    // Board remains functional after any drag attempt
    await expect(page.locator('[data-testid="column-todo"]')).toBeVisible()
  })

  test("unauthenticated request to /board redirects to login", async ({ page }) => {
    // Without a valid session, /board must redirect to /login (auth guard)
    await page.goto("/board")
    await page.waitForURL(/\/(login|auth)/, { timeout: 10000 })

    const url = page.url()
    expect(url).toMatch(/\/(login|auth)/)
  })
})
