# Sprint 15.2 — Corrección cierre Sprint 15.1 (Bootstrap)

**Estado:** in-progress
**Iniciado:** 2026-12-02
**Gestión:** Bootstrap (sin review gate del tablero)
**Base:** master @ c9aec28
**ADR activo:** ADR-001 (EdDSA + JWKS para auth humana)

## Regla de gate
- @qa RECHAZA cualquier criterio sin cumplir o defecto de seguridad
- Prohibido aprobar con defecto pendiente como sub-ticket
- NUEVA REGLA: @qa rechaza tests que verifiquen piezas aisladas sin al menos un test del flujo real. Si un test configura en el propio test lo que la app debería hacer (tokens, mocks del componente bajo prueba), es *test gaming*: rechazo.

## Tickets

| ID | Título | rework_count | Estado | commit_sha | Rechazos |
|----|--------|-------------|--------|------------|----------|
| SCRUM-073 | criterion_executor: arg order pytest | 1 | ⬜ todo | — | 0 |
| SCRUM-072 | Auth humana E2E: jwt() plugin + negative cache + env vars | 1 | ⬜ todo | — | 0 |

## Review Gate Log

| Ticket | Reviewer | Intento | Resultado |
|--------|----------|---------|-----------|
| (pendiente) | | | |

## Notas
- SCRUM-073: bug bloqueante — `-v` debe ir ANTES de `--` en subprocess pytest
- SCRUM-073: test nuevo debe usar tmp_path real, sin mocks de subprocess
- SCRUM-072: eliminar `setBearerToken()` del flujo de la app — test gaming
- SCRUM-072: negative cache kid desconocido (max 1 descarga JWKS/min por kid)
- SCRUM-072: jwt() plugin de Better Auth en frontend/src/lib/auth.ts
- SCRUM-072: env vars en docker-compose.prod.yml, .env.prod.example, README
- SCRUM-072: real_login_flow.spec.ts sin setBearerToken ni E2E_SKIP_AUTH
