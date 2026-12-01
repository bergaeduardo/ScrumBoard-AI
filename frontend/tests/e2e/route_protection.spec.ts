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
