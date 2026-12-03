import { test as base, expect } from "@playwright/test"
import { execSync } from "child_process"

type E2EUser = { email: string; password: string }

export const test = base.extend<{ e2eUser: E2EUser }>({
  e2eUser: async ({}, use) => {
    const email = `e2e-${Date.now()}@test.local`
    const password = "E2eTest-secure-pass-123!"
    // Seed via API endpoint (no page.route — llamada real HTTP)
    const baseUrl = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000"
    const apiUrl = process.env.API_BASE_URL ?? "http://localhost:8000"
    // Crear usuario via API de seed (solo disponible con APP_ENV != production)
    const resp = await fetch(`${apiUrl}/api/e2e/seed-user`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    })
    if (!resp.ok) throw new Error(`Failed to seed user: ${resp.status}`)
    await use({ email, password })
    // Teardown: eliminar usuario
    await fetch(`${apiUrl}/api/e2e/cleanup-user`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    })
  },
})
export { expect }
