import { test, expect } from "@playwright/test"

const mockTickets = [
  { id: "SCRUM-001", title: "Existing ticket", status: "todo", sprint_id: 1, type: "story", assignee_id: null, files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-01T00:00:00Z" },
]

test.beforeEach(async ({ page }) => {
  await page.route("**/api/tickets", route => {
    if (route.request().method() === "GET") {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
    } else {
      route.continue()
    }
  })
})

test("new_ticket_button_opens_modal", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  await page.click("[data-testid='new-ticket-btn']")
  await expect(page.locator("[data-testid='new-ticket-modal']")).toBeVisible()

  await expect(page.locator("[data-testid='ticket-title-input']")).toBeVisible()
  await expect(page.locator("[data-testid='ticket-type-select']")).toBeVisible()
  await expect(page.locator("[data-testid='ticket-estimate-input']")).toBeVisible()
})

test("creates_ticket_and_adds_card_to_board", async ({ page }) => {
  const created = {
    id: "SCRUM-NEW", title: "New test ticket", status: "todo",
    sprint_id: null, type: "story", assignee_id: null,
    files_touched: [], commit_sha: null, rework_count: 0, created_at: "2024-01-10T00:00:00Z",
  }

  await page.route("**/api/tickets", route => {
    if (route.request().method() === "POST") {
      route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(created) })
    } else {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
    }
  })

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  await page.click("[data-testid='new-ticket-btn']")
  await page.fill("[data-testid='ticket-title-input']", "New test ticket")
  await page.click("[data-testid='submit-ticket-btn']")

  await expect(page.locator("[data-testid='new-ticket-modal']")).not.toBeVisible({ timeout: 5000 })
  await expect(page.locator("[data-testid='ticket-SCRUM-NEW']")).toBeVisible()
})

test("cancel_button_closes_modal", async ({ page }) => {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })

  await page.click("[data-testid='new-ticket-btn']")
  await expect(page.locator("[data-testid='new-ticket-modal']")).toBeVisible()

  await page.click("button:has-text('Cancel')")
  await expect(page.locator("[data-testid='new-ticket-modal']")).not.toBeVisible()
})
