import { test, expect } from "@playwright/test"

// @dev actor: id=1, claims and works tickets
const devTicketTodo = {
  id: "FLOW-001",
  title: "Full flow: dev claim ticket",
  status: "todo",
  sprint_id: 1,
  type: "feat",
  assignee_id: null,
  files_touched: [],
  commit_sha: null,
  rework_count: 0,
  created_at: "2024-01-01T00:00:00Z",
}

// @qa actor: id=2, reviews tickets claimed by @dev (id=1)
const qaTicketInReview = {
  id: "FLOW-002",
  title: "Full flow: qa approve ticket",
  status: "in_review",
  sprint_id: 1,
  type: "feat",
  assignee_id: 1,
  files_touched: [],
  commit_sha: "abc123",
  rework_count: 0,
  created_at: "2024-01-01T00:00:00Z",
}

async function dragCard(
  page: import("@playwright/test").Page,
  sourceTestId: string,
  targetTestId: string,
) {
  const card = page.locator(`[data-testid='${sourceTestId}']`)
  const target = page.locator(`[data-testid='${targetTestId}']`)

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
}

// ─── Test 1 ───────────────────────────────────────────────────────────────────
// Human reaches the board (auth bypassed via E2E_SKIP_AUTH=true)
test("human_login_sees_board", async ({ page }) => {
  await page.route("**/api/tickets", route =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([devTicketTodo]),
    }),
  )

  await page.goto("/board")
  await page
    .waitForSelector("[data-testid='board-loading']", { state: "detached", timeout: 10000 })
    .catch(() => {})

  for (const col of ["todo", "in_progress", "in_review", "blocked", "done"]) {
    await expect(page.locator(`[data-testid="column-${col}"]`)).toBeVisible()
  }
  await expect(page.locator("[data-testid='ticket-FLOW-001']")).toBeVisible()
})

// ─── Test 2 ───────────────────────────────────────────────────────────────────
// @dev claims a ticket → board shows it in-progress (optimistic update)
test("dev_claim_updates_board", async ({ page }) => {
  await page.route(
    url => url.toString().includes("/api/tickets/FLOW-001/transition"),
    route => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ...devTicketTodo, status: "in_progress", assignee_id: 1 }),
    }),
  )
  await page.route("**/api/tickets", route =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([devTicketTodo]),
    }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-FLOW-001']", { timeout: 10000 })

  await dragCard(page, "ticket-FLOW-001", "column-in_progress")

  await expect(
    page.locator("[data-testid='column-in_progress'] [data-testid='ticket-FLOW-001']"),
  ).toBeVisible({ timeout: 5000 })
})

// ─── Test 3 ───────────────────────────────────────────────────────────────────
// @qa (different actor, id=2) completes a ticket → done column + completion badge
test("qa_complete_different_actor", async ({ page }) => {
  await page.route(
    url => url.toString().includes("/api/tickets/FLOW-002/transition"),
    route => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ...qaTicketInReview, status: "done" }),
    }),
  )
  await page.route("**/api/tickets", route =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([qaTicketInReview]),
    }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-FLOW-002']", { timeout: 10000 })

  await dragCard(page, "ticket-FLOW-002", "column-done")

  // Board shows ticket in done column (optimistic update)
  await expect(
    page.locator("[data-testid='column-done'] [data-testid='ticket-FLOW-002']"),
  ).toBeVisible({ timeout: 5000 })

  // Completion badge appears after API confirms
  await expect(page.locator("[data-testid='completion-badge']")).toBeVisible({ timeout: 5000 })
})

// ─── Test 4 ───────────────────────────────────────────────────────────────────
// Review gate: @dev cannot approve own ticket — API returns 403, board reverts
test("review_gate_enforced_e2e", async ({ page }) => {
  // Simulate the 403 that FastAPI enforces when actor_id == assignee_id
  await page.route(
    url => url.toString().includes("/api/tickets/FLOW-002/transition"),
    route => route.fulfill({
      status: 403,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Cannot approve your own ticket" }),
    }),
  )
  await page.route("**/api/tickets", route =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([qaTicketInReview]),
    }),
  )

  await page.goto("/board")
  await page.waitForSelector("[data-testid='ticket-FLOW-002']", { timeout: 10000 })

  await dragCard(page, "ticket-FLOW-002", "column-done")

  // Optimistic update fires briefly (ticket appears in done)
  await expect(
    page.locator("[data-testid='column-done'] [data-testid='ticket-FLOW-002']"),
  ).toBeVisible({ timeout: 3000 })

  // After 403, board reverts the ticket to in_review
  await expect(
    page.locator("[data-testid='column-in_review'] [data-testid='ticket-FLOW-002']"),
  ).toBeVisible({ timeout: 5000 })

  // Completion badge must NOT appear
  await expect(page.locator("[data-testid='completion-badge']")).not.toBeVisible()
})
