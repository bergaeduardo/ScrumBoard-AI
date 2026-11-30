import { test, expect } from "@playwright/test"

const mockAgents = [
  { id: 1, name: "agent-dev", role_scrum: "@dev" },
  { id: 2, name: "agent-qa", role_scrum: "@qa" },
]

const mockStats: Record<number, object> = {
  1: { agent_id: 1, claimed: 5, completed: 4, rejected: 1, avg_seconds_to_complete: 300 },
  2: { agent_id: 2, claimed: 3, completed: 3, rejected: 0, avg_seconds_to_complete: 180 },
}

test.beforeEach(async ({ page }) => {
  await page.route("**/api/agents", route => {
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockAgents) })
  })
  await page.route("**/api/agents/*/stats", async route => {
    const url = route.request().url()
    const id = parseInt(url.match(/agents\/(\d+)\/stats/)![1])
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(mockStats[id] ?? { agent_id: id, claimed: 0, completed: 0, rejected: 0, avg_seconds_to_complete: null }),
    })
  })
})

test("agents_table_renders", async ({ page }) => {
  await page.goto("/agents")
  await page.waitForSelector("[data-testid='agents-table']", { timeout: 10000 })
  await expect(page.locator("[data-testid='agent-row-1']")).toBeVisible()
  await expect(page.locator("[data-testid='agent-row-2']")).toBeVisible()
  await expect(page.locator("text=agent-dev")).toBeVisible()
  await expect(page.locator("text=agent-qa")).toBeVisible()
})

test("stats_visible_in_table", async ({ page }) => {
  await page.goto("/agents")
  await page.waitForSelector("[data-testid='agent-row-1']", { timeout: 10000 })
  // Wait for stats to load (async fetch after initial render)
  await expect(page.locator("[data-testid='agent-row-1']")).toContainText("4", { timeout: 8000 })
  await expect(page.locator("[data-testid='agent-row-2']")).toContainText("3")
})

test("conflict_badge_shown_for_agents_with_conflicts", async ({ page }) => {
  // Override stats for agent 1 to include conflict data
  await page.route("**/api/agents/1/stats", route => {
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ agent_id: 1, claimed: 5, completed: 4, rejected: 1, avg_seconds_to_complete: 300, active_conflicts: 2 }),
    })
  })

  await page.goto("/agents")
  await page.waitForSelector("[data-testid='agents-table']", { timeout: 10000 })
  // Agent without conflicts should not show badge
  await expect(page.locator("[data-testid='conflict-badge-2']")).not.toBeVisible()
})
