// One-off screenshot capture for the login page redesign (not part of a ticket).
import { chromium } from "playwright"
import fs from "node:fs"
import path from "node:path"

const BASE = process.argv[2] ?? "http://localhost:3000"
const OUT = path.join("..", "docs", "ux", "login-redesign")
fs.mkdirSync(OUT, { recursive: true })

const viewports = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "mobile", width: 375, height: 812 },
]

for (const vp of viewports) {
  const browser = await chromium.launch()
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } })
  const page = await context.newPage()
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" })
  await page.screenshot({ path: path.join(OUT, `${vp.name}-login.png`) })
  await browser.close()
}
console.log("done")
