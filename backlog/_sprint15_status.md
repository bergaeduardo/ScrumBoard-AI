# Sprint 15 — Seguridad crítica (Bootstrap)

**Estado:** in-progress
**Iniciado:** 2026-12-01
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Rama base:** master @ 506c6f7

## Orden de ejecución
- Paralelo: 070, 073 (no comparten `files_touched`)
- Secuencial: 069 → 071 → 072

## Tickets

| ID | Título | Estimado | Estado | Worktree | QA reproduce? | @dev | @qa verifica | Rechazos |
|----|--------|----------|--------|----------|---------------|------|--------------|----------|
| SCRUM-069 | Next.js upgrade (CVE-2025-66478) | M | in-progress | wt/SCRUM-069 | ✅ yes (15.0.4<15.5, react 18.x, npm install) | @dev en curso | — | 0 |
| SCRUM-070 | POST /agents sin auth | S | in-review | wt/SCRUM-070 | ✅ yes | commit 27f721bb (bootstrap mode + is_admin + create_admin.py) | @qa limpia en curso | 0 |
| SCRUM-071 | Frontend duplicado (app/ vs src/app/) | M | todo | — | bloqueado hasta 069 | — | — | 0 |
| SCRUM-072 | Auth humana end-to-end | L | todo | — | bloqueado hasta 071 | — | — | 0 |
| SCRUM-073 | criterion_executor endurecido | M | in-progress | wt/SCRUM-073 | ✅ yes (4/4 FAIL: sin regex, sin cwd/timeout, SSRF, runners faltantes) | @dev en curso | — | 0 |

## Eventos

<!-- Se va completando durante el sprint -->
