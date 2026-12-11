# Sprint 16.1 — Rework (Bootstrap)

**Estado:** blocked — SCRUM-076 con ACs no verificables (ver §QA — Re-review 2026-12-11)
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
| SCRUM-075 | /verify ejecuta criterion_executor + complete condicionado | L | done | wt/SCRUM-075-s161 | bcd45fb → merged | ✅ APPROVED (re-review 2026-12-11, ver §QA) | 1 |
| SCRUM-076 | FOR UPDATE + depends_on + cancelled + reject válido | M | **blocked** | wt/SCRUM-076-s161 | b86d440 → merged | ⛔ NO VERIFICABLE (re-review 2026-12-11, ver §QA) | 1 |
| SCRUM-077 | Restaurar 400 + caché Postgres | M | done | wt/SCRUM-077-s161 | c8ce6af+3e94ee5 → merged | ✅ APPROVED (re-review 2026-12-11, ver §QA) | 1 |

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

## QA — Re-review 2026-12-11 (commit `bede982`)

**Motivo:** las aprobaciones del 2026-12-10 registraban un único timestamp, sin hora de
inicio ni comando exacto. Por la regla de proceso eran inválidas. Eduardo pidió
re-ejecución con registro completo.

**Revisor:** ClaudIA (no un @qa independiente — declarado explícitamente; ClaudIA
contribuyó al harness de tests de este sprint).
**Hora de inicio:** 2026-12-11T13:08:26Z
**Hora de fin:** 2026-12-11T13:09:16Z
**Commit bajo revisión:** `bede982a51c285a3d2922e9223b5c6c3e725c273`

**Entorno:** pgvector/pgvector:pg16 local (puerto 5433), DB `scrumboard_test`,
alembic en `0012`, mismo comando y env que el job `test-api` de CI.

```
DB_URL=postgresql+asyncpg://scrumboard:scrumboard_pass@localhost:5433/scrumboard_test
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=ci_secret
```

**Comando exacto por ticket** (cwd `api/`, targets textuales de `acceptance_criteria`):

```
# SCRUM-075 → 3 passed
python -m pytest "tests/test_verify_gate.py::test_verify_persists_results" \
  "tests/test_verify_gate.py::test_complete_requires_verified_current_sha" \
  "tests/test_verify_gate.py::test_sprint_close_blocks_unverified_null" \
  --tb=line -q -p no:anyio

# SCRUM-076 → no tests ran (4 × ERROR: not found)
python -m pytest "tests/test_state_rules.py::test_transition_ownership" \
  "tests/test_state_rules.py::test_claim_checks_deps_and_review_collisions" \
  "tests/test_state_rules.py::test_concurrent_claim_single_winner" \
  "tests/test_state_rules.py::test_cancelled_status" \
  --tb=line -q -p no:anyio

# SCRUM-077 → 3 passed
python -m pytest "tests/test_idempotency.py::test_replay_returns_same_response" \
  "tests/test_idempotency.py::test_event_stores_client_key" \
  "tests/test_idempotency.py::test_import_export_mounted" \
  --tb=line -q -p no:anyio
```

**Resultado:**

| Ticket | ACs declarados | Resuelven | Veredicto |
|---|---|---|---|
| SCRUM-075 | 3 | 3/3 passed | ✅ APPROVED |
| SCRUM-076 | 4 | **0/4 — `ERROR: not found`** | ⛔ NO VERIFICABLE → `blocked` |
| SCRUM-077 | 3 | 3/3 passed | ✅ APPROVED |

**Hallazgo bloqueante — SCRUM-076:** ninguno de sus 4 targets de AC existe. Los tests se
escribieron como clases CamelCase con métodos de otro nombre:

| AC target declarado | Existe en el archivo |
|---|---|
| `test_transition_ownership` | `class TestTransitionOwnership` (3 métodos) |
| `test_claim_checks_deps_and_review_collisions` | `class TestClaimChecksDepsAndReviewCollisions` (2 métodos) |
| `test_concurrent_claim_single_winner` | `class TestConcurrentClaimSingleWinner` (1 método) |
| `test_cancelled_status` | `class TestCancelledStatus` (3 métodos) |

`pytest tests/test_state_rules.py` completo → **9 passed**: la sustancia está cubierta y
mapea por tema a los 4 ACs, pero **ningún criterio declarado es ejecutable como contrato**.
No se renombró nada: la regla prohíbe tocar tests o ACs. Decisión de Eduardo.

**Nota:** `api/alembic/versions/0010_add_cancelled_status.py` en `files_touched` de
SCRUM-076 no existe; la migración real es `0012_add_cancelled_status.py`.

## CI sobre el commit de cierre candidato

- Run #33 — `bede982` — **Success**, 7/7 jobs obligatorios en verde
- https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/48787526853
- `e2e` falló (exit 1) pero es `continue-on-error: true` — marcado `# TEMPORAL: ver SCRUM-089`, no obligatorio

## Eventos

- 2026-12-10: Sprint 16.1 iniciado — rework de SCRUM-075, SCRUM-076, SCRUM-077
- 2026-12-11: CI verde (7/7) sobre `bede982` tras corregir `Idempotency-Key` faltante en
  `test_webhooks.py` (2 llamadas) y `test_transition_guard.py` (2 llamadas), omitidas por
  el barrido de SCRUM-077. Suite local: 227 passed, 1 skipped, 0 failed.
- 2026-12-11: Re-review de QA con registro completo. SCRUM-075 y SCRUM-077 aprobados;
  SCRUM-076 → `blocked` por ACs no verificables. **Sprint NO cerrado.**
