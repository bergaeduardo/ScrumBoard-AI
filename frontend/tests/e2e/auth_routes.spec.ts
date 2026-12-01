import { test, expect } from "@playwright/test"

/**
 * SCRUM-071: Verifica que las rutas de autenticación (login, Better Auth) respondan.
 *
 * Ambos tests FALLAN hoy porque las rutas viven en frontend/src/app/ que Next.js
 * ignora cuando existe frontend/app/ en la raíz del proyecto.
 *
 * - /login       → solo en src/app/login/page.tsx       (ignorado)
 * - /api/auth/*  → solo en src/app/api/auth/[...all]/   (ignorado)
 */

test("login route responds 200", async ({ page }) => {
  const response = await page.goto("/login")

  // HOY FALLA: Next.js no encuentra /login (devuelve 404 o error page)
  // porque src/app/login/page.tsx es ignorado cuando app/ existe en la raíz.
  expect(response?.status()).toBe(200)

  // La página de login debe contener un formulario con campos de email y password
  await expect(page.locator("form")).toBeVisible()
  await expect(page.locator('input[type="email"], input[name="email"]')).toBeVisible()
  await expect(page.locator('input[type="password"], input[name="password"]')).toBeVisible()
})

test("better auth session endpoint responds", async ({ request }) => {
  // HOY FALLA: /api/auth/get-session devuelve 404 porque la ruta
  // src/app/api/auth/[...all]/route.ts es ignorada por Next.js.
  const response = await request.get("/api/auth/get-session")

  expect(response.status()).not.toBe(404)

  const contentType = response.headers()["content-type"] ?? ""
  expect(contentType).toContain("application/json")
})
