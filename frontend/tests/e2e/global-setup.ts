import { chromium, type FullConfig } from "@playwright/test"
import path from "node:path"

// Un solo login real por toda la corrida de e2e. Better Auth limita
// sign-in/sign-up a 3 cada 10s (mismo balde, por cliente) — con más de 3 spec
// files llamando a login() cada uno por su cuenta, la suite entera se vuelve
// flaky (confirmado: con retries:2 igual falla). Todos los archivos que solo
// necesitan ESTAR autenticados reutilizan este storageState; real_login_flow.spec.ts
// es la única excepción real (su propósito es probar el login por UI en sí mismo,
// ver SCRUM-089) y pisa el storageState por defecto con uno vacío.
export default async function globalSetup(config: FullConfig) {
  const project = config.projects[0]
  const baseURL = (project.use.baseURL as string) ?? "http://localhost:3001"

  const email = process.env.E2E_TEST_EMAIL ?? `e2e-shared-${Date.now()}@test.local`
  const password = process.env.E2E_TEST_PASSWORD ?? "E2eTest-secure-pass-123!"

  if (!process.env.E2E_TEST_EMAIL) {
    const resp = await fetch(`${baseURL}/api/auth/sign-up/email`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: baseURL },
      body: JSON.stringify({ email, password, name: "E2E Shared Setup User" }),
    })
    if (!resp.ok) {
      const body = await resp.text()
      throw new Error(`global-setup: Better Auth sign-up failed: ${resp.status} ${body}`)
    }
  }

  const browser = await chromium.launch()
  const page = await browser.newPage({ baseURL })
  await page.goto("/login")
  await page.locator('input[name="email"]').fill(email)
  await page.locator('input[name="password"]').fill(password)
  await Promise.all([
    page.waitForURL("**/board", { timeout: 15_000 }),
    page.locator('button[type="submit"]').click(),
  ])

  await page.context().storageState({ path: path.join(__dirname, ".auth", "shared-user.json") })
  await browser.close()
}
