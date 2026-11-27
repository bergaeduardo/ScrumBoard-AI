import { test, expect } from "@playwright/test"

const mockTickets = [
  { id: "SCRUM-001", title: "Setup repo", status: "todo", sprint_id: 1, type: "feat", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-01T00:00:00Z" },
  { id: "SCRUM-002", title: "Auth flow", status: "in_progress", sprint_id: 1, type: "feat", assignee_id: 1, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-02T00:00:00Z" },
  { id: "SCRUM-003", title: "API tests", status: "in_review", sprint_id: 1, type: "test", assignee_id: 1, files_touched: [], commit_sha: "abc123", rework_count: 0, created_at: "2024-01-03T00:00:00Z" },
  { id: "SCRUM-004", title: "DB migration", status: "blocked", sprint_id: 1, type: "chore", assignee_id: 1, files_touched: [], commit_sha: null, rework_count: 2, created_at: "2024-01-04T00:00:00Z" },
  { id: "SCRUM-005", title: "CI pipeline", status: "done", sprint_id: 1, type: "chore", assignee_id: 1, files_touched: [], commit_sha: "def456", rework_count: 0, created_at: "2024-01-05T00:00:00Z" },
  { id: "SCRUM-006", title: "Sprint 2 ticket", status: "todo", sprint_id: 2, type: "feat", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-06T00:00:00Z" },
]

test.beforeEach(async ({ page }) => {
  await page.route("**/api/tickets", route => {
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(mockTickets),
    })
  })
})

test("kanban_renders_all_columns", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='board-loading']", { state: "detached", timeout: 10000 }).catch(() => {})
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  for (const col of ["todo", "in_progress", "in_review", "blocked", "done"]) {
    await expect(page.locator(`[data-testid="column-${col}"]`)).toBeVisible()
  }
})

test("drag_drop_calls_transition_api", async ({ page }) => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  let capturedBody: any = null

  await page.route("**/api/tickets/SCRUM-001/transition", async route => {
    capturedBody = route.request().postDataJSON()
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ...mockTickets[0], status: "in_progress" }),
    })
  })

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  const card = page.locator("[data-testid='ticket-SCRUM-001']")
  const target = page.locator("[data-testid='column-in_progress']")

  const cardBox = await card.boundingBox()
  const targetBox = await target.boundingBox()
  expect(cardBox).not.toBeNull()
  expect(targetBox).not.toBeNull()

  const startX = cardBox!.x + cardBox!.width / 2
  const startY = cardBox!.y + cardBox!.height / 2
  const endX = targetBox!.x + targetBox!.width / 2
  const endY = targetBox!.y + targetBox!.height / 2

  await page.mouse.move(startX, startY)
  await page.mouse.down()
  await page.mouse.move(startX + 3, startY + 3)
  await page.mouse.move(endX, endY, { steps: 20 })
  await page.mouse.up()

  await page.waitForTimeout(800)

  expect(capturedBody).not.toBeNull()
  expect(capturedBody?.status).toBe("in_progress")
})

test("blocked_tickets_show_alert_badge", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-004']", { timeout: 10000 })

  const blockedTicket = page.locator("[data-testid='ticket-SCRUM-004']")
  await expect(blockedTicket).toBeVisible()
  await expect(blockedTicket.locator("[data-testid='blocked-badge']")).toBeVisible()

  // Confirm non-blocked tickets do NOT have the badge
  const todoTicket = page.locator("[data-testid='ticket-SCRUM-001']")
  await expect(todoTicket.locator("[data-testid='blocked-badge']")).not.toBeVisible()
})

test("sprint_filter_works", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  // Both sprint 1 and sprint 2 tickets are visible initially
  await expect(page.locator("[data-testid='ticket-SCRUM-001']")).toBeVisible()
  await expect(page.locator("[data-testid='ticket-SCRUM-006']")).toBeVisible()

  // Filter to sprint 1
  await page.locator("[data-testid='sprint-filter']").selectOption("1")

  // Sprint 1 ticket remains visible, sprint 2 ticket is gone
  await expect(page.locator("[data-testid='ticket-SCRUM-001']")).toBeVisible()
  await expect(page.locator("[data-testid='ticket-SCRUM-006']")).not.toBeVisible()

  // Switch to sprint 2
  await page.locator("[data-testid='sprint-filter']").selectOption("2")
  await expect(page.locator("[data-testid='ticket-SCRUM-006']")).toBeVisible()
  await expect(page.locator("[data-testid='ticket-SCRUM-001']")).not.toBeVisible()
})
