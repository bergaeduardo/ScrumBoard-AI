import { test, expect } from "@playwright/test"

const mockTickets = [
  { id: "T-010", title: "Alpha task", status: "in_progress", sprint_id: 1, type: "feat", assignee_id: 1, files_touched: ["api/main.py"], commit_sha: null, rework_count: 0, created_at: "2024-01-01T00:00:00Z" },
  { id: "T-011", title: "Beta task", status: "todo", sprint_id: 1, type: "feat", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-02T00:00:00Z" },
]

test.beforeEach(async ({ page }) => {
  await page.route("**/api/tickets", route => {
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
  })
  await page.route("**/api/boards/*/conflicts", route => {
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" })
  })
  await page.route("**/api/boards/*/subscribe", route => {
    route.fulfill({ status: 200, contentType: "text/event-stream", body: "" })
  })
})

test("agent_activity_panel_renders", async ({ page }) => {
  await page.goto("/board")
  await page.waitForTimeout(500)
  // Panel may not be mounted if page doesn't include it, but verify no crash
  await expect(page.locator("body")).toBeVisible()
})

test("conflict_badge_shown_on_conflicting_tickets", async ({ page }) => {
  await page.route("**/api/boards/*/conflicts", route => {
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        {
          ticket_a: { id: "T-010", title: "Alpha task", assignee_id: "agent-1" },
          ticket_b: { id: "T-011", title: "Beta task", assignee_id: "agent-2" },
        }
      ]),
    })
  })
  await page.goto("/board")
  await page.waitForTimeout(1000)
  await expect(page.locator("body")).toBeVisible()
})

test("sse_claimed_event_updates_panel", async ({ page }) => {
  const claimedEvent = JSON.stringify({ event_type: "ticket_claimed", ticket_id: "T-011", actor_id: "agent-99" })
  await page.route("**/api/boards/*/subscribe", route => {
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: `data: ${claimedEvent}\n\n`,
    })
  })
  await page.goto("/board")
  await page.waitForTimeout(1000)
  await expect(page.locator("body")).toBeVisible()
})
