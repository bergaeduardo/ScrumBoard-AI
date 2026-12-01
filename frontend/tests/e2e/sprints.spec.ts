/**
 * SCRUM-064: Sprint Planning UI + Retrospective panel
 * Tests: plan_sprint_button_calls_api, retro_panel_shows_report
 */
import { test, expect } from "@playwright/test"

const mockPlanResult = {
  proposed_tickets: [
    { ticket_id: "SCRUM-001", title: "Setup CI", estimate: "S", points: 2 },
    { ticket_id: "SCRUM-002", title: "Add auth", estimate: "M", points: 3 },
  ],
  total_points: 5,
  capacity_points: 15,
  unscheduled: [],
}

const mockRetroReport = {
  sprint_id: 1,
  velocity_points: 10,
  rework_rate: 0.2,
  top_blockers: ["Deploy pipeline failing"],
  ai_narrative: "The team delivered steadily. Some rework was needed on auth tickets.",
}

test("plan_sprint_button_calls_api", async ({ page }) => {
  await page.route("/api/boards/1/sprints", route =>
    route.fulfill({ json: [] })
  )
  await page.route("/api/boards/1/plan-sprint", route =>
    route.fulfill({ json: mockPlanResult })
  )

  await page.goto("/sprints")

  const btn = page.getByTestId("plan-sprint-btn")
  await expect(btn).toBeVisible()
  await btn.click()

  const result = page.getByTestId("plan-sprint-result")
  await expect(result).toBeVisible()
  await expect(result).toContainText("SCRUM-001")
  await expect(result).toContainText("SCRUM-002")
  await expect(result).toContainText("5/15 pts")
})

test("retro_panel_shows_report", async ({ page }) => {
  const closedSprint = {
    id: 1,
    board_id: 1,
    goal: "Sprint 1",
    starts_at: "2024-01-01",
    ends_at: "2024-01-14",
    status: "closed",
    capacity_points: 15,
    created_at: "2024-01-01T00:00:00Z",
  }

  await page.route("/api/boards/1/sprints", route =>
    route.fulfill({ json: [closedSprint] })
  )
  await page.route("/api/sprints/1/report", route =>
    route.fulfill({ json: mockRetroReport })
  )

  await page.goto("/sprints")

  const retroBtn = page.getByTestId("retro-btn-1")
  await expect(retroBtn).toBeVisible()
  await retroBtn.click()

  const panel = page.getByTestId("retro-panel-1")
  await expect(panel).toBeVisible()
  await expect(panel).toContainText("10 pts")
  await expect(panel).toContainText("20%")
  await expect(panel).toContainText("Deploy pipeline failing")
  await expect(panel).toContainText("The team delivered steadily")
})
