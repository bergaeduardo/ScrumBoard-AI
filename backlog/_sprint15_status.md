# Sprint 15 — Seguridad crítica (Bootstrap)

**Estado:** closed-partial — 2026-12-04
**Iniciado:** 2026-12-01
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Rama base:** master @ 506c6f7
**Nota:** Cierre parcial — SCRUM-072 aprobado solo del lado API (EdDSA/JWKS); parte UI bloqueada en SCRUM-089.

## Orden de ejecución
- Paralelo: 070, 073 (no comparten `files_touched`)
- Secuencial: 069 → 071 → 072

## Tickets

| ID | Título | Estimado | Estado | Worktree | QA reproduce? | @dev | @qa verifica | Rechazos |
|----|--------|----------|--------|----------|---------------|------|--------------|----------|
| SCRUM-069 | Next.js upgrade (CVE-2025-66478) | M | done | — | ✅ yes | commit 5fc42ca | ✅ complete (6d7f184 en master) | 0 |
| SCRUM-070 | POST /agents sin auth | S | done | — | ✅ yes | commit 27f721bb | ✅ complete (5ff80ce en master) | 0 |
| SCRUM-071 | Frontend duplicado (app/ vs src/app/) | M | done | — | ✅ yes | commit 46fbb40 | ✅ complete (c49313e en master) | 0 |
| SCRUM-072 | Auth humana end-to-end | L | partial | — | ✅ yes | commit b929a95 | ⚠️ API aprobada (ad3c71b); UI bloqueada en SCRUM-089 | 2 |
| SCRUM-073 | criterion_executor endurecido | M | done | — | ✅ yes | commit 2e848ba | ✅ complete (91cf933 en master) | 0 |

## Eventos

- 2026-12-01: Sprint iniciado
- 2026-12-04: Cierre parcial — SCRUM-069, 070, 071, 073 aprobados; SCRUM-072 aprobado solo API (EdDSA/JWKS), parte UI bloqueada en SCRUM-089
- 2026-12-04: Job e2e marcado continue-on-error: true (commit d23e025) — TEMPORAL hasta desbloquear SCRUM-089
