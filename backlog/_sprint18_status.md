# Sprint 18 — Release candidate v1.2 (Dogfooding, mismas reglas del 17)

**Estado:** planning
**Iniciado:** 2026-12-21
**Gestión:** Dogfooding, igual que Sprint 17 — el tablero gestiona el estado de sus propios
tickets vía una instancia de gestión separada. El desarrollo real sigue en el checkout de
siempre (`C:\Users\Eduardo\Documents\Proyectos\ScrumBoard-AI`); la instancia de gestión solo
trackea estado, no corre el código de los tickets que está desarrollando.
**Contexto:** Cierre de Sprint 17 (CI run #45, 8/8 verde) + 18 PRs de Dependabot mergeadas +
fix del trigger `pull_request` de ci.yml. Quedaron 3 PRs de Dependabot bloqueadas sin
mergear (#14 typescript, #18 eslint, #21 eslint-config-next) — ver `SCRUM-093`.

## Reglas de proceso

Las mismas de Sprint 17:
- **@qa** DEBE registrar hora de inicio, hora de fin y comando exacto. Aprobación sin esos
  datos es inválida.
- **PROHIBIDO** cambiar un test o criterio de aceptación para poner el CI en verde. Criterio
  incorrecto → `blocked` + avisar a Eduardo.
- El sprint **cierra solo** con los 8 jobs obligatorios en verde sobre el commit de cierre
  (link obligatorio).
- Límite: **3 runs en rojo por ticket** → `blocked`.
- Los criterios se prueban por la ruta real (HTTP/MCP real); un test que llama al usecase
  o a un mock en lugar de la ruta real no prueba el criterio.

## Limpieza del backlog (2026-12-21, antes de arrancar)

Verificado por grep en `api/app` (bootstrap mode HTTP y `_verify_hs256_jwt` no existen,
solo EdDSA/JWKS) y contra `_sprint151_status.md` (SCRUM-070 "Eliminar bootstrap mode HTTP",
done) antes de cancelar — no se canceló nada a ciegas:

| Ticket | Motivo de cancelación |
|---|---|
| SCRUM-085 | `create_agent` ya usa `require_admin_auth` como `Depends()` — no hay duplicación que refactorizar |
| SCRUM-086 | El bootstrap mode con la race condition ya no existe en el código |
| SCRUM-087 | `_verify_hs256_jwt` no existe; `_verify_eddsa_jwt` ya valida `exp` vía `verify_exp: True` de PyJWT |
| SCRUM-088 | `BETTER_AUTH_SECRET` no se usa en `api/app/main.py`; la verificación es EdDSA/JWKS, no HMAC con secreto compartido |

Los 4 quedan `status: cancelled` en su YAML, con el razonamiento completo documentado ahí
mismo (no se borraron, quedan como registro histórico).

## Alcance

Orden por prioridad:

1. **SCRUM-092 (P0):** las tools MCP de transición (`submit_review_ticket`, `complete_ticket`,
   `reject_ticket`, `verify_ticket`) llaman a sus rutas reales (`/submit_review`, `/complete`,
   `/reject`, `/verify`) y envían `Idempotency-Key`. Test contra la API real, no con
   respx/mocks: una tool MCP mueve un ticket y el estado cambia de verdad en la base de
   datos.
2. **SCRUM-094 (P0, nuevo):** frontend de `node:25-alpine` (EOL 2026-06-01) a
   `node:26-alpine` (LTS), Dockerfile + `actions/setup-node` en ci.yml. Además,
   `.github/dependabot.yml` ignora `version-update:semver-major` para los ecosistemas
   `docker` y `github-actions` — esos bumps mayores se revisan a mano de ahora en más (como
   se hizo manualmente con las 21 PRs del lote anterior).
3. **SCRUM-089 (P1):** un solo intento. Si el job `e2e` no queda en verde, usar los logs de
   "Dump container logs on failure" para diagnosticar. Si aun así no cierra, documentarlo en
   el README como limitación conocida de v1.2, dejarlo `blocked` y queda para v1.3 — no
   forzar un segundo intento.
4. **SCRUM-084 y SCRUM-093 (P2):** solo si sobra presupuesto después de 1-3.

## Criterio de salida

- Demo de punta a punta **solo por MCP** contra la instancia de gestión: `@po` importa un
  ticket → `@dev` hace `claim`, implementa y `submit_review` → `@qa` (sesión limpia) hace
  `verify` → `complete`. Adjuntar los `events` del ticket como evidencia.
- CI 8/8 en verde con link al run, sobre el commit de cierre.
- Después del cierre: tag `v1.2.0` y release en GitHub, con notas que incluyan las
  limitaciones conocidas (p. ej. SCRUM-089 si queda `blocked`).

## Pendiente de definir antes de implementar

- Infraestructura de dogfooding de este sprint (tag `v1.2-gate`, re-pin de la instancia de
  gestión existente en `ScrumBoard-AI-mgmt` o una nueva, agentes/tokens) — no se armó
  todavía; es el siguiente paso antes de tocar código.
- `docs/ROADMAP.md` quedó vacío por error de Eduardo (olvidó aplicar los cambios) — ya se
  completó (2026-12-23) y se repasó contra el trabajo de este archivo: todo coincide
  (mismo commit de verificación `ee9feec` para 085-088, mismo alcance de Sprint 18).
  Referencias rotas detectadas en el ROADMAP, sin corregir (no son mías para arreglar a
  ciegas): menciona `claude/PLAN_MEJORAS.md` (el archivo real está en `docs/PLAN_MEJORAS.md`,
  no en `claude/`) y `claude/PENDIENTES.md` (no existe en ningún lado del repo, ni en
  worktrees).

## Eventos

- 2026-12-21: Sprint planificado. Backlog limpiado (085-088 cancelados, verificado antes por
  grep). SCRUM-094 creado. Pendiente: armar infraestructura de dogfooding y arrancar por
  SCRUM-092.
- 2026-12-23: `docs/ROADMAP.md` completado por Eduardo. Repasado contra este archivo —
  consistente en su totalidad. Afinados 2 detalles de redacción (convención par/LTS vs
  impar/Current de Node en SCRUM-094; mención explícita de v1.3 si SCRUM-089 queda
  `blocked`). Reportadas a Eduardo las referencias rotas del ROADMAP a `claude/PLAN_MEJORAS.md`
  y `claude/PENDIENTES.md`, sin corregir por iniciativa propia.
