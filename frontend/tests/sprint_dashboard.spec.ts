import { test, expect } from "@playwright/test"

const mockSprint = {
  id: 1,
  board_id: 1,
  goal: "Build MVP",
  starts_at: "2024-01-01",
  ends_at: "2024-01-07",
  status: "planned",
  capacity_points: 20,
  budget_usd: 50.0,
  created_at: "2024-01-01T00:00:00Z",
  active_ticket_count: 3,
  consumed_budget_usd: 12.5,
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/sprints/1", (route) => {
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(mockSprint),
    })
  })
})

test("dashboard_shows_goal_and_capacity", async ({ page }) => {
  await page.route("**/api/stream", (route) => {
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: ": keepalive\n\n",
    })
  })

  await page.goto("/sprint/1")
  await page
    .waitForSelector("[data-testid='sprint-loading']", { state: "detached", timeout: 10000 })
    .catch(() => {})

  await expect(page.locator("[data-testid='sprint-goal']")).toContainText("Build MVP")
  await expect(page.locator("[data-testid='capacity-points']")).toContainText("20")
  await expect(page.locator("[data-testid='budget-consumed']")).toContainText("12.50")
})

test("burndown_has_daily_datapoints", async ({ page }) => {
  await page.route("**/api/stream", (route) => {
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: ": keepalive\n\n",
    })
  })

  await page.goto("/sprint/1")
  await page.waitForSelector("[data-testid='burndown-chart']", { timeout: 10000 })

  // 2024-01-01 through 2024-01-07 inclusive = 7 days
  // today (2026-xx-xx) is after ends_at so all 7 days appear
  const points = page.locator("[data-testid='burndown-point']")
  await expect(points).toHaveCount(7)
})

test("status_badge_updates_via_sse", async ({ page }) => {
  await page.route("**/api/stream", (route) => {
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: 'data: {"type":"sprint_status_updated","sprint_id":1,"status":"active"}\n\n',
    })
  })

  await page.goto("/sprint/1")
  await page.waitForSelector("[data-testid='status-badge']", { timeout: 10000 })

  // The SSE event updates the badge from "planned" → "active"
  await expect(page.locator("[data-testid='status-badge']")).toHaveText("active", {
    timeout: 5000,
  })
})
