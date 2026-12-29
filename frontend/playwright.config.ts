import { defineConfig, devices } from "@playwright/test"

// When PLAYWRIGHT_BASE_URL is set (CI with docker compose stack),
// skip the dev-server webServer and hit the already-running container.
const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3001"
const useDockerStack = !!process.env.PLAYWRIGHT_BASE_URL

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 1,
  workers: 1,
  reporter: "list",
  // Un solo login real para toda la corrida (ver global-setup.ts) — Better Auth
  // limita sign-in/sign-up a 3 cada 10s, y con varios spec files cada uno
  // logueándose por su cuenta la suite se vuelve flaky. real_login_flow.spec.ts
  // pisa esto con un storageState vacío porque necesita loguearse de verdad.
  globalSetup: "./tests/e2e/global-setup.ts",
  use: {
    baseURL,
    trace: "on-first-retry",
    viewport: { width: 1600, height: 900 },
    storageState: "./tests/e2e/.auth/shared-user.json",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  ...(useDockerStack
    ? {}
    : {
        webServer: {
          command: "npm run dev -- --port 3001",
          url: "http://localhost:3001",
          reuseExistingServer: !process.env.CI,
          timeout: 60000,
          env: {
            API_URL: "http://localhost:8000",
          },
        },
      }),
})
