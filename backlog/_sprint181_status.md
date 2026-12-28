# Sprint 18.1 — SCRUM-095 (Idempotency-Key en el frontend)

**Estado:** in-progress
**Iniciado:** 2026-12-28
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
