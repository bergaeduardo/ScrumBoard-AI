// Reusable UX screenshot capture for Sprint 19 before/after evidence.
// Usage: node scripts/ux_capture.mjs <label> [baseUrl] [email] [password]
//   node scripts/ux_capture.mjs SCRUM-097-antes http://localhost:3001
// Writes to ../docs/ux/<label>/{desktop,mobile}-0N-<screen>.png
import { chromium } from "playwright"
import fs from "node:fs"
import path from "node:path"

const label = process.argv[2]
if (!label) {
  console.error("Usage: node scripts/ux_capture.mjs <label> [baseUrl] [email] [password]")
  process.exit(1)
}
const BASE = process.argv[3] ?? "http://localhost:3001"
const EMAIL = process.argv[4] ?? "eduardo@scrumboard.local"
const PASSWORD = process.argv[5] ?? "Trial-ffce7ad4!"
const OUT = path.join("..", "docs", "ux", label)
fs.mkdirSync(OUT, { recursive: true })

const viewports = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "mobile", width: 375, height: 812 },
]

async function login(page) {
  await page.goto(`${BASE}/login`)
  await page.locator('input[name="email"]').fill(EMAIL)
  await page.locator('input[name="password"]').fill(PASSWORD)
  await Promise.all([
    page.waitForURL("**/board", { timeout: 15000 }),
    page.locator('button[type="submit"]').click(),
  ])
}

for (const vp of viewports) {
  const browser = await chromium.launch()
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()

  await page.goto(`${BASE}/login`)
  await page.screenshot({ path: `${OUT}/${vp.name}-01-login.png`, fullPage: true })

  await login(page)

  await page.goto(`${BASE}/board`)
  await page.waitForTimeout(800)
  await page.screenshot({ path: `${OUT}/${vp.name}-02-board.png`, fullPage: true })

  const ticket = page.locator('[data-testid^="ticket-"]').first()
  if (await ticket.count() > 0) {
    await ticket.click()
    await page.waitForTimeout(500)
    await page.screenshot({ path: `${OUT}/${vp.name}-03-ticket-detail.png`, fullPage: true })
  }

  await page.goto(`${BASE}/board`)
  await page.waitForTimeout(600)

  const newTicketBtn = page.locator('[data-testid="new-ticket-btn"]')
  if (await newTicketBtn.count() > 0) {
    await newTicketBtn.click()
    await page.waitForTimeout(400)
    await page.screenshot({ path: `${OUT}/${vp.name}-04-new-ticket.png`, fullPage: true })
    await page.keyboard.press("Escape")
  }

  await page.goto(`${BASE}/sprints`)
  await page.waitForTimeout(600)
  await page.screenshot({ path: `${OUT}/${vp.name}-05-sprints.png`, fullPage: true })

  await page.goto(`${BASE}/admin`)
  await page.waitForTimeout(600)
  await page.screenshot({ path: `${OUT}/${vp.name}-06-admin.png`, fullPage: true })

  await page.goto(`${BASE}/agents`)
  await page.waitForTimeout(600)
  await page.screenshot({ path: `${OUT}/${vp.name}-07-agents.png`, fullPage: true })

  await browser.close()
  console.log(`done: ${vp.name} -> ${OUT}`)
}
