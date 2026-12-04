import { test as base, expect, type Page } from "@playwright/test"

type E2EUser = { email: string; password: string }

export const test = base.extend<{ e2eUser: E2EUser }>({
  e2eUser: async ({}, use) => {
    const email = `e2e-${Date.now()}@test.local`
    const password = "E2eTest-secure-pass-123!"
    const baseUrl = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3001"

    // Create user via Better Auth native sign-up endpoint.
    // Origin header is required by Better Auth's CSRF guard; Node.js fetch
    // does not set it automatically (no browser context).
    const resp = await fetch(`${baseUrl}/api/auth/sign-up/email`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: baseUrl },
      body: JSON.stringify({ email, password, name: "E2E Test User" }),
    })
    if (!resp.ok) {
      const body = await resp.text()
      throw new Error(`Better Auth sign-up failed: ${resp.status} ${body}`)
    }

    await use({ email, password })
    // No teardown needed — CI uses fresh containers per run
  },
})

/**
 * Real browser login. On failure it reports WHY (sign-in response, error shown
 * on the login page, final URL) instead of a bare waitForURL timeout.
 */
export async function login(page: Page, user: E2EUser): Promise<void> {
  await page.goto("/login")
  await page.locator('input[name="email"]').fill(user.email)
  await page.locator('input[name="password"]').fill(user.password)

  const signInResponse = page.waitForResponse(
    (r) => r.url().includes("/api/auth/sign-in/email"),
    { timeout: 15_000 },
  )
  await page.locator('button[type="submit"]').click()

  const res = await signInResponse
  if (!res.ok()) {
    throw new Error(`sign-in failed: HTTP ${res.status()} ${await res.text()}`)
  }
  const setCookie = res.headers()["set-cookie"] ?? ""
  if (!setCookie.includes("session_token")) {
    throw new Error(`sign-in returned ${res.status()} but no session cookie: ${setCookie}`)
  }

  try {
    await page.waitForURL("**/board", { timeout: 15_000 })
  } catch {
    const alert = await page.locator('main [role="alert"]').allTextContents()
    const cookies = (await page.context().cookies()).map((c) => c.name)
    throw new Error(
      `login did not reach /board. url=${page.url()} alert=${JSON.stringify(alert)} cookies=${JSON.stringify(cookies)}`,
    )
  }
}

export { expect }
