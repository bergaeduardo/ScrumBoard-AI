import { test, expect } from "@playwright/test"

const mockTickets = [
  { id: "SCRUM-001", title: "Authentication flow", status: "todo", sprint_id: 1, type: "feat", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-01T00:00:00Z" },
  { id: "SCRUM-002", title: "Database migration", status: "in_progress", sprint_id: 1, type: "chore", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-02T00:00:00Z" },
  { id: "SCRUM-003", title: "Fix payment bug", status: "done", sprint_id: 1, type: "fix", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-03T00:00:00Z" },
]

const searchResults = [
  { id: "SCRUM-001", title: "Authentication flow", score: 0.92 },
]

test.beforeEach(async ({ page }) => {
  await page.route("**/api/tickets", route => {
    if (route.request().method() === "GET") {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
    } else {
      route.continue()
    }
  })
  await page.route("**/api/tickets/search", route => {
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ results: searchResults }),
    })
  })
})

test("search_highlights_matching_cards", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  await page.fill("[data-testid='search-input']", "auth")
  await page.waitForTimeout(400)

  const matchCard = page.locator("[data-testid='ticket-SCRUM-001']")
  await expect(matchCard).toBeVisible()
})

test("non_matching_cards_are_dimmed", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-002']", { timeout: 10000 })

  await page.fill("[data-testid='search-input']", "auth")
  await page.waitForTimeout(400)

  const dimmedCard = page.locator("[data-testid='ticket-SCRUM-002']")
  const opacity = await dimmedCard.evaluate(el => window.getComputedStyle(el).opacity)
  expect(parseFloat(opacity)).toBeLessThan(1)
})

test("clear_button_restores_full_board", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  await page.fill("[data-testid='search-input']", "auth")
  await page.waitForTimeout(400)
  await expect(page.locator("[data-testid='search-clear']")).toBeVisible()

  await page.click("[data-testid='search-clear']")
  await page.waitForTimeout(200)

  for (const id of ["SCRUM-001", "SCRUM-002", "SCRUM-003"]) {
    const card = page.locator(`[data-testid='ticket-${id}']`)
    const opacity = await card.evaluate(el => window.getComputedStyle(el).opacity)
    expect(parseFloat(opacity)).toBeCloseTo(1, 1)
  }
})
