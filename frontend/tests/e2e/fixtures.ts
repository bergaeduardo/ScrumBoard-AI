import { test as base, expect } from "@playwright/test"

type E2EUser = { email: string; password: string }

export const test = base.extend<{ e2eUser: E2EUser }>({
  e2eUser: async ({}, use) => {
    const email = `e2e-${Date.now()}@test.local`
    const password = "E2eTest-secure-pass-123!"
    const baseUrl = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000"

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
export { expect }
