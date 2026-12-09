# Sprint 15.1 — Corrección cierre Sprint 15 (Bootstrap)

**Estado:** ✅ CERRADO
**Iniciado:** 2026-12-01
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Rama base:** master @ ccbc371
**ADR activo:** ADR-001 (EdDSA + JWKS para auth humana)

## Regla de gate (proceso corregido)
@qa RECHAZA (reject + comentario) cualquier ticket con un criterio sin cumplir o defecto de seguridad.
Prohibido aprobar y abrir sub-ticket. Un rechazo cuenta para el límite de 3.

## Orden de ejecución
- Paralelo (no comparten archivos): 069, 073
- Secuencial: 070 → 071 → 072

## Tickets

| ID | Título | rework_count | Estado | commit_sha | Rechazos |
|----|--------|-------------|--------|------------|----------|
| SCRUM-069 | Dockerfile lockfile + CI builds | 0 | ✅ done (en master) | 946e052 | 0 |
| SCRUM-070 | Eliminar bootstrap mode HTTP | 2 | ✅ done | 45a8266 | 2 |
| SCRUM-071 | Middleware protege 4 rutas | 0 | ✅ done (en master) | 9b1d896 | 0 |
| SCRUM-072 | Auth EdDSA+JWKS end-to-end (ADR-001) | 0 | 🔵 in_review | 1cd1f66 | 0 |
| SCRUM-073 | criterion_executor allowlist estricta | 0 | ✅ done (en master) | 56ab26b | 0 |

## Review Gate Log

| Ticket | Reviewer | Intento | Resultado |
|--------|----------|---------|-----------|
| SCRUM-069 | @qa | 1 | ✅ APPROVED (4/4) |
| SCRUM-070 | @qa | 1 | ❌ REJECTED — CA3 test setup inválido (bootstrap mode eliminado) |
| SCRUM-070 | @qa | 2 | ❌ REJECTED — test_create_agent_requires_auth falla por fixture con Postgres real |
| SCRUM-070 | @qa | 3 | ✅ APPROVED (3/3) — bootstrap mode eliminado; mock correcto; create_admin.py presente |
| SCRUM-071 | @qa | 1 | ✅ APPROVED |
| SCRUM-072 | @qa | 1 | 🔄 verificando (sesión SCRUM-072-qa-verify) |
| SCRUM-073 | @qa | 1 | ✅ APPROVED (6/6) |

## Commits en master (mergeados)

| Merge commit | Ticket |
|---|---|
| (merge) | feat/SCRUM-069-s151 → 946e052 |
| (merge) | feat/SCRUM-073-s151 → 56ab26b |
| (merge) | feat/SCRUM-071-s151 → 9b1d896 |

## Notas
- Bootstrap mode aplicado manualmente
- SCRUM-070 en tercer intento (si @qa rechaza → blocked, avisar a Eduardo)
- SCRUM-072 primer intento (el más complejo: EdDSA+JWKS end-to-end)
- ADR-001 creado en docs/decisions/
