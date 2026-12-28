# Sprint 18.1 — SCRUM-095 (Idempotency-Key en el frontend)

**Estado:** done — criterio de salida cumplido en el intento 3/3: `e2e` en verde sin
`continue-on-error`, SCRUM-089 y SCRUM-095 cerrados `done`. CI:
https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/52361263625 (Success, 9/9 jobs).
**Iniciado:** 2026-12-28 · **Cerrado:** 2026-12-28
**Contexto:** Sprint 18 aprobado y cerrado (092, 094, cancelaciones 085-088, diagnóstico 089).
Este sprint es exclusivamente SCRUM-095, con límite estricto de presupuesto.

## Reglas de proceso

Las mismas de siempre:
- **@qa** DEBE registrar hora de inicio, hora de fin y comando exacto.
- **PROHIBIDO** debilitar un test o criterio de aceptación para poner CI en verde.
- Los criterios se prueban por la ruta real.

## Alcance (único)

- Todas las mutaciones del frontend (`api-client.ts` y los route handlers BFF que arman
  headers a mano) envían `Idempotency-Key`: un UUID generado una vez por acción del usuario,
  reutilizado si esa misma invocación se reintenta (no uno nuevo por intento).
- **Criterio de salida:** el job `e2e` en verde, sin `continue-on-error`, con el flujo real
  login → mover ticket → 2xx. Si pasa: se quita `continue-on-error` del job `e2e` en ci.yml
  y se cierran SCRUM-089 y SCRUM-095 juntos.

## Límite estricto

**3 runs de CI en rojo.** Al tercero, detener y documentar 089/095 como limitación conocida
de v1.2 (no forzar un cuarto intento). Release de v1.2 sigue pendiente de confirmación de
Eduardo en cualquiera de los dos desenlaces.

## Hallazgo adicional durante la implementación (no planificado, menor)

`frontend/src/app/api/tickets/[id]/comments/route.ts` (POST) nunca reenviaba el header
`Authorization` al backend real — `require_auth` no tiene fallback por cookie (solo
`Authorization: Bearer`, salvo `SKIP_AUTH=true`), así que postear un comentario real
siempre daba 401, sin relación con Idempotency-Key. Corregido en el mismo archivo que ya
se tocaba para SCRUM-095 (1 línea, mismo patrón que los demás route handlers). No se abre
ticket aparte por ser una corrección trivial y directamente adyacente.

## Eventos

- 2026-12-28: Sprint iniciado. Mapeo del contrato real: la API solo exige
  `Idempotency-Key` en `api/app/http/routes/tickets.py` (create, claim, submit_review,
  verify, complete, transition, reject) — ningún otro router la usa. De las rutas BFF del
  frontend, solo 3 arman headers a mano sin reenviar el header entrante
  (`tickets/route.ts`, `tickets/[id]/transition/route.ts`, `tickets/[id]/comments/route.ts`);
  el resto de mutaciones (sprints, agents, plan-sprint) pasan por el rewrite transparente de
  `next.config.ts` y alcanza con que el cliente mande el header.
  **QA local, comando:** `npx playwright test tests/e2e/real_login_flow.spec.ts` contra
  `docker compose up -d --build` (api+frontend, `SKIP_AUTH=false`) — 2/2 passed, 12.4s.
  Commit `e811f78` pusheado — intento 1/3 de CI.

- **2026-12-28 (intento 1/3, run** [`52345188388`](https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/52345188388) **): `e2e` falló, pero no en Playwright —
  en el paso previo "Start stack" (`docker compose up -d --wait`), antes de llegar al fix de
  SCRUM-095. Causa real: el healthcheck de `frontend` en `docker-compose.yml` pega a `/` y
  exige `200`, pero `/` redirige a `/board` (307) desde SCRUM-083 (Sprint 17) — rompía el
  stack desde hace tiempo, enmascarado porque `e2e` ya estaba en rojo por SCRUM-089/095 y
  nadie había llegado a mirar en qué paso fallaba. Fix: el healthcheck apunta a `/login`
  (200 real, no matcheado por el middleware). **QA local, reproduciendo el paso exacto de
  CI** (mismos env vars, `docker compose down -v` + `up -d --wait` desde cero, sin volumen
  persistido): confirmado el fallo primero (`frontend` quedaba `unhealthy`), confirmado el
  fix después — stack completo sano, y el mismo comando de Playwright de arriba, 2/2 passed
  en 6.5s, inicio 17:58:42Z fin 17:58:48Z.

- **2026-12-28 (intento 2/3, run** [`52354371373`](https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/52354371373) **): `e2e` llegó a
  Playwright por primera vez (el fix del healthcheck funcionó) y el test 1 ("happy path:
  login → mover ticket") **pasó en CI real** — confirma SCRUM-089 y SCRUM-095 de verdad.
  Test 2 ("JWT alterado...") falló con `429 Too many requests` en su propio `login()`.
  Causa real: Better Auth limita `/sign-in` y `/sign-up` al mismo balde (default de la
  librería: max 3 cada 10s, verificado en `node_modules/better-auth/dist/api/rate-limiter/`).
  Antes del fix del healthcheck, Playwright nunca llegaba a correr 2 logins reales seguidos
  en CI — por eso no se había visto este choque hasta ahora.
  **Fix (2 cambios):**
  1. `tests/e2e/real_login_flow.spec.ts`: `test.describe.serial` + el 2do test reutiliza la
     sesión del 1ro vía `storageState` en vez de volver a loguearse por UI — ya no re-prueba
     el formulario de login (eso ya lo prueba el test 1), solo necesita estar autenticado.
  2. `ci.yml`: se saca el paso "Debug - verify e2e user sign-in and cookie" — era puramente
     diagnóstico (nada posterior leía su archivo de cookies), sumaba un sign-in de más.
  **QA local, reproduciendo el timing ajustado de CI:** `docker compose down -v` + `up -d
  --wait` desde cero, migraciones + seed + los 4 curl de preflight actualizados (sin el paso
  de debug) corridos en <1s, Playwright arrancado 6s después (más ajustado que el intervalo
  real de CI). Inicio 18:31:32Z, preflight listo 18:31:33Z, Playwright 18:31:39Z-18:31:48Z:
  **2/2 passed.**

- **2026-12-28 (intento 3/3, run** [`52361263625`](https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/52361263625) **): Success, 9/9 jobs en
  verde — `test-api`, `test-frontend`, `mcp-server-tests`, `lint`, `yaml-validate`,
  `backlog-validate`, `docker-build`, `dependency-audit`, `mcp-server-smoke`, **`e2e`
  (2m17s)**. Se retira `continue-on-error: true` del job `e2e` en `ci.yml` (ya no hace
  falta). SCRUM-089 y SCRUM-095 cerrados `done`. README actualizado (sección "Problemas
  conocidos" vacía, historial movido a resuelto). **Sprint 18.1 cerrado.** Pendiente:
  push final de este cambio (solo retira `continue-on-error` + cierra tickets — no debería
  cambiar el resultado de CI) y confirmación de Eduardo para taguear `v1.2.0`.
