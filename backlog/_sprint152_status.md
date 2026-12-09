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
| SCRUM-073 | criterion_executor: arg order pytest | 1 | ❌ rejected | b2ff466 | 1 |
| SCRUM-072 | Auth humana E2E: jwt() plugin + negative cache + env vars | 1 | ⬜ todo | — | 0 |

## Review Gate Log

| Ticket | Reviewer | Intento | Resultado |
|--------|----------|---------|-----------|
| SCRUM-073 | @qa | 1 | ❌ REJECTED — ver detalle abajo |

## QA Review — SCRUM-073 @ b2ff466 (2026-12-09)

### VEREDICTO: ❌ REJECTED

**Criterios verificados: 4/6**

#### Criterio 1 — test_rejects_unsafe_targets: PASS (lógica) / ERROR (fixture teardown)
#### Criterio 2 — test_runs_in_worktree_with_timeout: PASS (lógica) / ERROR (fixture teardown)
#### Criterio 3 — test_http_probe_allowlist: PASS (lógica) / ERROR (fixture teardown)
#### Criterio 4 — test_playwright_and_vitest_runners: PASS (lógica) / ERROR (fixture teardown)
#### Criterio 5 — test_execute_real_passing_test: ❌ NOT FOUND en `test_criterion_executor.py`
#### Criterio 6 — test_execute_real_failing_test: ❌ NOT FOUND en `test_criterion_executor.py`

**Defecto 1 — Wrong file (bloquea criterios 5 y 6):**
Los tests `test_execute_real_passing_test` y `test_execute_real_failing_test` fueron escritos
en `test_criterion_executor_new.py` en lugar de `test_criterion_executor.py`.
Los ACs especifican el path exacto `test_criterion_executor.py::test_execute_real_*`.
Pytest retorna exit code 4 (collected 0 items / no match). Los tests SÍ pasan en el archivo
nuevo, pero no cumplen el criterio de aceptación tal como está escrito.

**Defecto 2 — Fixture teardown falla en criterios 1-4 (bloquea exit code):**
Los tests en `test_criterion_executor.py` no tienen el marker `no_db`. La fixture autouse
`manage_agent_db_state` ejecuta `_remove_conftest_agent_sync()` en teardown, lo que intenta
una conexión Postgres (`localhost:5432`) que no está disponible en este entorno. Exit code 1.
Corrección: agregar `pytestmark = pytest.mark.no_db` en `test_criterion_executor.py` (igual
que se hizo en `test_criterion_executor_new.py`).

**Corrección mínima para rework:**
1. Mover `test_execute_real_passing_test` y `test_execute_real_failing_test` a
   `test_criterion_executor.py` (o bien renombrar el archivo nuevo al nombre correcto).
2. Agregar `pytestmark = pytest.mark.no_db` en `test_criterion_executor.py`.
3. Los tests reales (sin mock) están bien implementados — solo el archivo es incorrecto.

---

## Notas
- SCRUM-073: bug bloqueante — `-v` debe ir ANTES de `--` en subprocess pytest
- SCRUM-073: test nuevo debe usar tmp_path real, sin mocks de subprocess
- SCRUM-072: eliminar `setBearerToken()` del flujo de la app — test gaming
- SCRUM-072: negative cache kid desconocido (max 1 descarga JWKS/min por kid)
- SCRUM-072: jwt() plugin de Better Auth en frontend/src/lib/auth.ts
- SCRUM-072: env vars en docker-compose.prod.yml, .env.prod.example, README
- SCRUM-072: real_login_flow.spec.ts sin setBearerToken ni E2E_SKIP_AUTH
