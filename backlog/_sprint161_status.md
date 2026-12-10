# Sprint 16.1 — Rework (Bootstrap)

**Estado:** in-progress
**Iniciado:** 2026-12-10
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Contexto:** Revisión externa Sprint 16 — 074 ✅ y 078 ✅ aprobados; 075/076/077 con defectos críticos.

## Reglas de proceso

- **@qa** DEBE registrar hora de inicio, hora de fin y comando exacto en este archivo. Aprobación sin esos datos es inválida.
- **PROHIBIDO** cambiar un test o criterio de aceptación para poner el CI en verde. Si un criterio parece incorrecto → marcar `blocked` y notificar a Eduardo.
- El sprint **cierra solo** con los 7 jobs obligatorios en verde sobre el commit de cierre (link obligatorio).
- Límite: **3 runs en rojo por ticket** → `blocked` + notificar a Eduardo.

## Orden de ejecución

- SCRUM-075 y SCRUM-076 pueden avanzar en paralelo
- SCRUM-077 después de que ambos estén done (sus clientes deben enviar la clave)

## Tickets

| ID | Título | Estimado | Estado | Worktree | Commit | @qa | Rechazos |
|----|--------|----------|--------|----------|--------|-----|----------|
| SCRUM-075 | /verify ejecuta criterion_executor + complete condicionado | L | done | wt/SCRUM-075-s161 | bcd45fb → merged | ✅ APPROVED 2026-12-10T16:04:25Z | 1 |
| SCRUM-076 | FOR UPDATE + depends_on + cancelled + reject válido | M | done | wt/SCRUM-076-s161 | b86d440 → merged | ✅ APPROVED 2026-12-10T16:04:14Z | 1 |
| SCRUM-077 | Restaurar 400 + caché Postgres | M | done | wt/SCRUM-077-s161 | c8ce6af+3e94ee5 → merged | ✅ APPROVED 2026-12-10T16:15:21Z | 1 |

## Defectos a corregir por ticket

### SCRUM-075
- `/verify` solo cambia estado; NUNCA llama `criterion_executor`
- `passed`, `output_digest`, `verified_by`, `commit_sha_verified` nunca se escriben
- `complete` no verifica `commit_sha_verified == ticket.commit_sha`

### SCRUM-076
- Falta `SELECT … FOR UPDATE` en `claim`
- `claim` no verifica `depends_on` ni colisiones con `in_review`
- Estado `cancelled` no existe (ni en DB ni en state machine)
- `reject` desde cualquier estado, debería ser solo desde `in_review` (422 en otro estado)

### SCRUM-077
- `require_idempotency_key` auto-genera UUID en lugar de retornar 400
- Caché en memoria compartida sin aislamiento por actor/endpoint
- Test AC-1 fue debilitado en commit 766ab53 — DEBE restaurarse junto con la implementación

## Eventos

- 2026-12-10: Sprint 16.1 iniciado — rework de SCRUM-075, SCRUM-076, SCRUM-077
