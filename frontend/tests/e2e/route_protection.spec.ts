import { test, expect } from "@playwright/test"

/**
 * SCRUM-071: Verifica que /board esté protegido por autenticación.
 *
 * HOY FALLA porque src/middleware.ts (que contiene el guard de /board → /login)
 * es ignorado por Next.js cuando existe un directorio app/ en la raíz del proyecto.
 * Next.js solo carga middleware.ts si está en frontend/middleware.ts (a nivel de raíz).
 *
 * NOTA PARA EL FIX: Este test también requiere correr el servidor sin
 * E2E_SKIP_AUTH=true para verificar el redirect post-fix. El guard en
 * src/middleware.ts hace early-return cuando E2E_SKIP_AUTH=true.
 */

test("board redirects to login without session", async ({ browser }) => {
  // Contexto limpio sin cookies ni sesión previa
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()

  try {
    await page.goto("/board")

    // HOY FALLA: Next.js sirve /board sin verificación de sesión porque
    // src/middleware.ts no está en la ubicación correcta y nunca se ejecuta.
    // El board carga directamente en lugar de redirigir a /login.
    await expect(page).toHaveURL(/\/login/, { timeout: 5000 })

    // Si llegamos aquí (post-fix), /login debe mostrar el formulario de autenticación
    await expect(page.locator("form")).toBeVisible()
  } finally {
    await context.close()
  }
})

/**
 * SCRUM-071 — Attack tests para rutas NO protegidas actualmente.
 *
 * HOY FALLAN porque middleware.ts solo cubre /board/:path* en su matcher
 * y solo comprueba pathname.startsWith("/board") en la lógica de guard.
 * /admin, /agents y /sprints no están en el matcher ni en ningún if,
 * por lo que Next.js los sirve directamente devolviendo 200 en vez de
 * redirigir a /login.
 *
 * ESPERADO post-fix: el matcher y el guard en middleware.ts deben incluir
 * estas tres rutas, y los tests pasarán al recibir redirect a /login.
 */

test("GET /admin redirects to /login without session", async ({ browser }) => {
  // HOY FALLA: config.matcher = ["/board/:path*"] — /admin nunca pasa por el
  // middleware. Next.js devuelve 200 y sirve la página de admin sin auth.
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()

  try {
    await page.goto("/admin")
    await expect(page).toHaveURL(/\/login/, { timeout: 5000 })
    await expect(page.locator("form")).toBeVisible()
  } finally {
    await context.close()
  }
})

test("GET /agents redirects to /login without session", async ({ browser }) => {
  // HOY FALLA: config.matcher = ["/board/:path*"] — /agents nunca pasa por el
  // middleware. Next.js devuelve 200 y sirve la página de agents sin auth.
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()

  try {
    await page.goto("/agents")
    await expect(page).toHaveURL(/\/login/, { timeout: 5000 })
    await expect(page.locator("form")).toBeVisible()
  } finally {
    await context.close()
  }
})

test("GET /sprints redirects to /login without session", async ({ browser }) => {
  // HOY FALLA: config.matcher = ["/board/:path*"] — /sprints nunca pasa por el
  // middleware. Next.js devuelve 200 y sirve la página de sprints sin auth.
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()

  try {
    await page.goto("/sprints")
    await expect(page).toHaveURL(/\/login/, { timeout: 5000 })
    await expect(page.locator("form")).toBeVisible()
  } finally {
    await context.close()
  }
})
