# Sprint 16 — Review gate íntegro (Bootstrap)

**Estado:** closed — 2026-12-09
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Dependencia:** Sprint 15 closed-partial (SCRUM-089 bloqueado)

## Orden de ejecución
- Secuencial: 074 → 075, 076 → 077 → 078
- 075 depende de 073 + 074; 076 depende de 074

## Tickets

| ID | Título | Estimado | Estado | Worktree | @dev | @qa verifica | Rechazos |
|----|--------|----------|--------|----------|------|--------------|----------|
| SCRUM-074 | Cerrar bypass review gate en /transition | S | done | — | 97e3a75 en master | pendiente status file | 0 |
| SCRUM-075 | POST /tickets/{id}/verify + complete condicionado | L | done | — | fd7eefe en master | ✅ APPROVED 5f798eb | 0 |
| SCRUM-076 | Reglas máquina de estados (owners, deps, concurrencia) | M | done | — | 6c3a7dd en master | pendiente status file | 0 |
| SCRUM-077 | Idempotency-Key real + montar router import/export | M | done | wt/SCRUM-077-s16 | 802c5e3 en master | ✅ APPROVED | 0 |
| SCRUM-078 | MCP: token por agente + tools faltantes | M | done | wt/SCRUM-078-s16 | 620cdd6 en master | ✅ APPROVED | 0 |

## Reglas de límite de costo
- Si un ticket supera **3 intentos de CI en rojo** → marcarlo `blocked` y notificar al humano

## Eventos

- 2026-12-04: Sprint iniciado; SCRUM-074 y 075 arrancados
- 2026-12-05: SCRUM-075 @qa APPROVED (5f798eb); merge SCRUM-075+076 (0c1d20f)
- 2026-12-09: SCRUM-073 rework#2 @qa APPROVED (9c14365) → merge 7eb78ea
- 2026-12-09: SCRUM-077 @qa APPROVED → merge (802c5e3)
- 2026-12-09: SCRUM-078 @qa APPROVED → merge (620cdd6)
- 2026-12-09: Sprint 16 cerrado — 5/5 tickets aprobados
