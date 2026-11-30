import { test, expect } from "@playwright/test"

const mockSprints = [
  {
    id: 1, board_id: 1, goal: "Sprint 1 Goal",
    starts_at: "2024-01-01", ends_at: "2024-01-14",
    status: "planning", capacity_points: 20, created_at: "2024-01-01T00:00:00Z",
  },
  {
    id: 2, board_id: 1, goal: "Sprint 2 Goal",
    starts_at: "2024-01-15", ends_at: "2024-01-28",
    status: "active", capacity_points: 30, created_at: "2024-01-02T00:00:00Z",
  },
]

test.beforeEach(async ({ page }) => {
  await page.route("**/api/boards/1/sprints", route => {
    if (route.request().method() === "GET") {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockSprints) })
    } else {
      route.continue()
    }
  })
})

test("sprint_list_renders_rows", async ({ page }) => {
  await page.goto("/sprints")
  await page.waitForSelector("[data-testid='sprint-row-1']", { timeout: 10000 })
  await expect(page.locator("[data-testid='sprint-row-1']")).toBeVisible()
  await expect(page.locator("[data-testid='sprint-row-2']")).toBeVisible()
  await expect(page.locator("text=Sprint 1 Goal")).toBeVisible()
  await expect(page.locator("text=Sprint 2 Goal")).toBeVisible()
})

test("create_sprint_adds_to_list", async ({ page }) => {
  const newSprint = {
    id: 3, board_id: 1, goal: "New Sprint",
    starts_at: null, ends_at: null,
    status: "planning", capacity_points: null, created_at: "2024-02-01T00:00:00Z",
  }

  await page.route("**/api/boards/1/sprints", route => {
    if (route.request().method() === "POST") {
      route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(newSprint) })
    } else {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockSprints) })
    }
  })

  await page.goto("/sprints")
  await page.waitForSelector("[data-testid='sprint-row-1']", { timeout: 10000 })

  await page.fill("[data-testid='sprint-goal-input']", "New Sprint")
  await page.click("[data-testid='create-sprint-btn']")

  await expect(page.locator("[data-testid='sprint-row-3']")).toBeVisible({ timeout: 5000 })
})

test("activate_sprint_changes_status", async ({ page }) => {
  const activated = { ...mockSprints[0], status: "active" }

  await page.route("**/api/sprints/1", route => {
    if (route.request().method() === "PATCH") {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(activated) })
    }
  })

  await page.goto("/sprints")
  await page.waitForSelector("[data-testid='activate-sprint-1']", { timeout: 10000 })
  await page.click("[data-testid='activate-sprint-1']")

  await expect(page.locator("[data-testid='sprint-row-1'] >> text=active")).toBeVisible({ timeout: 5000 })
})

test("close_sprint_removes_close_button", async ({ page }) => {
  const closed = { ...mockSprints[1], status: "closed" }

  await page.route("**/api/sprints/2", route => {
    if (route.request().method() === "PATCH") {
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(closed) })
    }
  })

  await page.goto("/sprints")
  await page.waitForSelector("[data-testid='close-sprint-2']", { timeout: 10000 })
  await page.click("[data-testid='close-sprint-2']")

  await expect(page.locator("[data-testid='close-sprint-2']")).not.toBeVisible({ timeout: 5000 })
  await expect(page.locator("[data-testid='sprint-row-2'] >> text=closed")).toBeVisible()
})
