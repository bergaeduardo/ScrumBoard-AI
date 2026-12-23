# Roadmap ScrumBoard-AI — desde el 2026-12-21

> Rutas: en el proyecto de Claude estos documentos viven en `claude/`; en el repo, en `docs/` (`docs/ROADMAP.md`, `docs/PLAN_MEJORAS.md`, `docs/PENDIENTES.md`). Las referencias de abajo usan las rutas del repo.

Estado: Sprints 0–17 cerrados. Review gate íntegro (16.2), CI real 8/8 (Sprint 17, run #45). Historial de revisiones en `docs/PLAN_MEJORAS.md`.

## Limpieza del backlog (sin trabajo de código)
- **SCRUM-085, 086, 087, 088 → `cancelled` (obsoletos).** Se resolvieron de raíz en el Sprint 15.1: el bootstrap HTTP de `POST /agents` se eliminó y `_verify_hs256_jwt` ya no existe (la API solo acepta EdDSA vía JWKS). Verificado en master @ ee9feec: no queda código HS256 en `api/app`. SCRUM-088 **no** es un riesgo vigente.
- SCRUM-084 sigue vigente (conftest con teardown de Postgres en tests que no usan DB): chore chico.

## Sprint 18 — Release candidate v1.2
| Prioridad | Ticket | Motivo |
|---|---|---|
| P0 | **SCRUM-092** — tools MCP de transición llaman a rutas reales | MCP es la forma en que los agentes operan (entregable de Fase 3). Hoy `submit_review`, `complete`, `reject` y `verify` por MCP no funcionan. |
| P0 | **SCRUM-094 (nuevo)** — runtime Node soportado | Dependabot subió el frontend a `node:25-alpine`; Node 25 está EOL desde 01-jun-2026. Pasar a Node 26 LTS y configurar Dependabot para no proponer majors impares ni saltos de major en imágenes base sin revisión. |
| P1 | **SCRUM-089** — login humano | Un único intento acotado con los logs de contenedores del job e2e. Si no se resuelve, se documenta como limitación conocida de v1.2 y queda para v1.3. |
| P2 | SCRUM-084, SCRUM-093 | Mantenimiento. |

**Criterio de salida del Sprint 18:** demo de punta a punta **solo por MCP**: @po importa un ticket → @dev hace claim, implementa y submit_review → @qa (sesión limpia) verify → complete. Todo en la instancia de gestión, con CI 8/8 en verde. Luego tag `v1.2.0` y release en GitHub.

## Después de v1.2 (decisión del humano)
- **Mantenimiento:** solo bugs y Dependabot revisado.
- **Sprint 19 de producto:** P-001 (feed de actividad del agente) y P-002 (vista "oficina" animada), ver `docs/PENDIENTES.md`.
