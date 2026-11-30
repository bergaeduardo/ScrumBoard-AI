import { test, expect } from "@playwright/test"

test.describe("Admin panel (SCRUM-055)", () => {
  test("admin_page_renders_agent_table", async ({ page }) => {
    await page.goto("/admin")
    const table = page.locator("[data-testid='agent-table']")
    await expect(table).toBeVisible({ timeout: 10000 })
  })

  test("delete_agent_removes_row", async ({ page }) => {
    await page.goto("/admin")
    const rows = page.locator("[data-testid='agent-row']")
    await expect(rows.first()).toBeVisible({ timeout: 10000 })

    const initialCount = await rows.count()
    if (initialCount === 0) {
      // No agents to delete — just verify the table is present
      await expect(page.locator("[data-testid='agent-table']")).toBeVisible()
      return
    }

    // Click first delete button
    await page.locator("[data-testid^='delete-agent-']").first().click()
    // Row count decreases by 1
    await expect(rows).toHaveCount(initialCount - 1, { timeout: 5000 })
  })
})
