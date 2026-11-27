import { test, expect } from "@playwright/test"

const mockTickets = [
  {
    id: "SCRUM-001",
    title: "Setup repo",
    status: "todo",
    sprint_id: 1,
    type: "feat",
    assignee_id: null,
    files_touched: [],
    commit_sha: null,
    rework_count: 0,
    created_at: "2024-01-01T00:00:00Z",
  },
]

const mockDetail = {
  id: "SCRUM-001",
  sprint_id: 1,
  type: "feat",
  title: "Setup repo",
  body: null,
  estimate: "3",
  status: "todo",
  assignee_id: 7,
  files_touched: [],
  commit_sha: null,
  rework_count: 0,
  created_at: "2024-01-01T00:00:00Z",
}

async function setupBaseRoutes(page: import("@playwright/test").Page) {
  await page.route("**/api/tickets", route => {
    if (route.request().url().match(/\/api\/tickets\/[^/]/)) {
      return route.continue()
    }
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(mockTickets),
    })
  })
  await page.route("**/api/tickets/SCRUM-001", route =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(mockDetail),
    }),
  )
  await page.route("**/api/tickets/SCRUM-001/criteria", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )
  await page.route("**/api/tickets/SCRUM-001/events", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )
}

async function openPanel(page: import("@playwright/test").Page) {
  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })
  await page.click("[data-testid='ticket-SCRUM-001']")
  await page.waitForSelector("[data-testid='ticket-detail-panel']", { timeout: 5000 })
}

test("panel_opens_on_card_click", async ({ page }) => {
  await setupBaseRoutes(page)
  await openPanel(page)

  await expect(page.locator("[data-testid='ticket-detail-panel']")).toBeVisible()
  await expect(page.locator("[data-testid='detail-title']")).toHaveText("Setup repo")
  await expect(page.locator("[data-testid='detail-status']")).toHaveText("todo")
  await expect(page.locator("[data-testid='detail-assignee']")).toContainText("7")
  await expect(page.locator("[data-testid='detail-estimate']")).toHaveText("3")
})

test("criteria_show_pass_fail_and_digest", async ({ page }) => {
  const mockCriteria = [
    {
      id: 1,
      ticket_id: "SCRUM-001",
      description: "All unit tests pass",
      runner: "pytest",
      target: "tests/",
      passed: true,
      output_digest: "abc123def456",
      last_run_at: "2024-01-01T10:00:00Z",
    },
    {
      id: 2,
      ticket_id: "SCRUM-001",
      description: "Coverage > 80%",
      runner: "coverage",
      target: "80",
      passed: false,
      output_digest: "deadbeef0001",
      last_run_at: "2024-01-01T10:00:00Z",
    },
  ]

  await page.route("**/api/tickets", route => {
    if (route.request().url().match(/\/api\/tickets\/[^/]/)) return route.continue()
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
  })
  await page.route("**/api/tickets/SCRUM-001", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockDetail) }),
  )
  await page.route("**/api/tickets/SCRUM-001/criteria", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockCriteria) }),
  )
  await page.route("**/api/tickets/SCRUM-001/events", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })
  await page.click("[data-testid='ticket-SCRUM-001']")
  await page.waitForSelector("[data-testid='ticket-detail-panel']", { timeout: 5000 })
  await page.waitForSelector("[data-testid='criterion-1']", { timeout: 5000 })

  await expect(page.locator("[data-testid='criterion-badge-1']")).toHaveText("passed")
  await expect(page.locator("[data-testid='criterion-digest-1']")).toHaveText("abc123def456")

  await expect(page.locator("[data-testid='criterion-badge-2']")).toHaveText("failed")
  await expect(page.locator("[data-testid='criterion-digest-2']")).toHaveText("deadbeef0001")
})

test("event_timeline_chronological", async ({ page }) => {
  const mockEvents = [
    {
      id: 10,
      type: "ticket.completed",
      actor_id: 2,
      ticket_id: "SCRUM-001",
      payload: {},
      created_at: "2024-01-03T12:00:00Z",
    },
    {
      id: 8,
      type: "ticket.claimed",
      actor_id: 1,
      ticket_id: "SCRUM-001",
      payload: {},
      created_at: "2024-01-01T09:00:00Z",
    },
    {
      id: 9,
      type: "ticket.submitted_review",
      actor_id: 1,
      ticket_id: "SCRUM-001",
      payload: {},
      created_at: "2024-01-02T15:30:00Z",
    },
  ]

  await page.route("**/api/tickets", route => {
    if (route.request().url().match(/\/api\/tickets\/[^/]/)) return route.continue()
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
  })
  await page.route("**/api/tickets/SCRUM-001", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockDetail) }),
  )
  await page.route("**/api/tickets/SCRUM-001/criteria", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )
  await page.route("**/api/tickets/SCRUM-001/events", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockEvents) }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })
  await page.click("[data-testid='ticket-SCRUM-001']")
  await page.waitForSelector("[data-testid='ticket-detail-panel']", { timeout: 5000 })
  await page.waitForSelector("[data-testid='event-item-8']", { timeout: 5000 })

  const items = page.locator("[data-testid^='event-item-']")
  const count = await items.count()
  expect(count).toBe(3)

  // Verify chronological order: id 8 (Jan 1), id 9 (Jan 2), id 10 (Jan 3)
  await expect(items.nth(0).locator("[data-testid='event-type-8']")).toHaveText("ticket.claimed")
  await expect(items.nth(1).locator("[data-testid='event-type-9']")).toHaveText("ticket.submitted_review")
  await expect(items.nth(2).locator("[data-testid='event-type-10']")).toHaveText("ticket.completed")

  // Verify actor is shown
  await expect(page.locator("[data-testid='event-actor-8']")).toContainText("1")
  await expect(page.locator("[data-testid='event-actor-10']")).toContainText("2")
})

test("comment_box_posts_and_appears", async ({ page }) => {
  const newComment = {
    id: 42,
    ticket_id: "SCRUM-001",
    author_id: 1,
    body: "This is a test comment",
    created_at: "2024-01-05T08:00:00Z",
  }

  await page.route("**/api/tickets", route => {
    if (route.request().url().match(/\/api\/tickets\/[^/]/)) return route.continue()
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockTickets) })
  })
  await page.route("**/api/tickets/SCRUM-001", route => {
    if (route.request().url().includes("/comments")) return route.continue()
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(mockDetail) })
  })
  await page.route("**/api/tickets/SCRUM-001/criteria", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )
  await page.route("**/api/tickets/SCRUM-001/events", route =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  )
  await page.route("**/api/tickets/SCRUM-001/comments", route =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(newComment),
    }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-SCRUM-001']", { timeout: 10000 })
  await page.click("[data-testid='ticket-SCRUM-001']")
  await page.waitForSelector("[data-testid='ticket-detail-panel']", { timeout: 5000 })
  await page.waitForSelector("[data-testid='comment-input']", { timeout: 5000 })

  await page.fill("[data-testid='comment-input']", "This is a test comment")
  await page.click("[data-testid='comment-submit']")

  await page.waitForSelector("[data-testid='comment-42']", { timeout: 5000 })
  await expect(page.locator("[data-testid='comment-body-42']")).toHaveText("This is a test comment")
})
