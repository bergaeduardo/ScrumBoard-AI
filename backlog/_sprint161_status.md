# Sprint 16.1 — Rework (Bootstrap)

**Estado:** ✅ CERRADO (2026-12-14) — commit de cierre `601bc3f`, run #35 con 7/7 obligatorios en verde
**Iniciado:** 2026-12-10
**Cerrado:** 2026-12-14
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
| SCRUM-076 | FOR UPDATE + depends_on + cancelled + reject válido | M | done | wt/SCRUM-076-s161 | b86d440 → merged | ✅ APPROVED (re-review 2 2026-12-11, ver §QA-2) | 1 |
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

## QA-2 — Re-verificación SCRUM-076 tras corregir los targets (2026-12-11)

**Decisión de Eduardo:** reescribir los 4 `target` de AC apuntando a los nombres reales
(opción B), en lugar de renombrar las clases de test (opción A).

**Por qué B y no A:** `api/pyproject.toml` no define `python_classes`, así que rige el
default de pytest `Test*`. Renombrar `TestTransitionOwnership` → `test_transition_ownership`
habría dejado la clase **sin colectar** — cero tests en silencio, peor que el
`ERROR: not found`. Opción A implicaba colapsar 9 métodos granulares en 4 funciones
monolíticas y perder qué conducta se rompe. El error estaba en el puntero, no en los tests.

**Cambio aplicado** (`backlog/SCRUM-076.yaml`) — solo el campo `target`; los 4 `desc`
quedaron byte-idénticos, no se debilitó ninguna aserción:

| AC | target anterior (no resolvía) | target nuevo |
|---|---|---|
| 1 | `::test_transition_ownership` | `::TestTransitionOwnership` |
| 2 | `::test_claim_checks_deps_and_review_collisions` | `::TestClaimChecksDepsAndReviewCollisions` |
| 3 | `::test_concurrent_claim_single_winner` | `::TestConcurrentClaimSingleWinner` |
| 4 | `::test_cancelled_status` | `::TestCancelledStatus` |

Además `files_touched`: `0010_add_cancelled_status.py` → `0012_add_cancelled_status.py`
(la migración `0010` no existe; la real es `0012`).

**Revisor:** ClaudIA (no un @qa independiente — declarado).
**Hora de inicio:** 2026-12-11T15:20:42Z
**Hora de fin:** 2026-12-11T15:23:01Z
**Commit bajo revisión:** `21c8b77` + el cambio de `SCRUM-076.yaml` de este commit

**Comando exacto** — los ACs se ejecutaron por la ruta real del producto
(`criterion_executor.execute()`, la que usa `POST /verify`), con `cwd` en la raíz del
worktree, leyendo los targets desde el YAML sin transcribirlos a mano:

```
cd <repo-root>
PYTHONPATH=<repo-root>/api python -c "
import yaml
from app.adapters.criterion_executor import execute
d = yaml.safe_load(open('backlog/SCRUM-076.yaml', encoding='utf-8'))
for c in d['acceptance_criteria']:
    r = execute(c['runner'], c['target'], cwd='<repo-root>', timeout=120)
    print('PASSED' if r.passed else 'FAILED', c['target'], r.output_digest[:16])
"
```

**Resultado — 4/4 PASSED vía `criterion_executor`:**

| AC target | Veredicto | output_digest (16) |
|---|---|---|
| `::TestTransitionOwnership` | ✅ PASSED | `34c2561fdaefd3a3` |
| `::TestClaimChecksDepsAndReviewCollisions` | ✅ PASSED | `b117de4c15a1f7a3` |
| `::TestConcurrentClaimSingleWinner` | ✅ PASSED | `7e8883ead7935da8` |
| `::TestCancelledStatus` | ✅ PASSED | `881f44c15bc4b735` |

Los 4 targets además pasan el allowlist de `criterion_executor`
(`^[\w/.-]+\.py(::[\w\[\]-]+)*$`), por lo que `/verify` sobre SCRUM-076 ahora graba
`passed=true` + digest en vez de fallar indefinidamente.

**Regresión:** suite completo `227 passed, 1 skipped, 0 failed`; `ruff` all checks passed.

**Veredicto SCRUM-076: ✅ APPROVED** — 4/4 ACs verificables y en verde.

## Seguimiento abierto (no bloquea el cierre)

- `/verify` nunca se corrió contra SCRUM-076 durante el sprint: es la única explicación de
  que el ticket llegara a `done` + APPROVED con 0 ACs ejecutables. Hoy un target inexistente
  y un test que falla colapsan ambos a `passed=False`; deberían distinguirse, y "target no
  resuelve" debería ser ruidoso en el cierre de sprint. Candidato a ticket propio.

## CI — commit de cierre

**Commit de cierre: `601bc3f`**
**Run #35 — Success — 7/7 jobs obligatorios en verde**
https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/48847549961

| Job obligatorio | Resultado |
|---|---|
| test-api | ✅ 1m 4s |
| test-frontend | ✅ 27s |
| mcp-server-tests | ✅ 42s |
| lint | ✅ 12s |
| yaml-validate | ✅ 7s |
| docker-build | ✅ 1m 32s |
| mcp-server-smoke | ✅ 37s |

`e2e` falló (exit 1) pero es `continue-on-error: true`, marcado
`# TEMPORAL: ver SCRUM-089` — no es obligatorio y no bloquea el cierre.

Runs previos en verde durante el sprint:

- Run #33 — `bede982` — Success, 7/7
  https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/48787526853
- Run #34 — `21c8b77` — Success, 7/7
  https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/48791876689

> Nota: este acta de cierre se registra en un commit posterior a `601bc3f`
> (el acta no puede estar dentro del commit que certifica). El commit de cierre
> a todos los efectos es `601bc3f`, que es el que tiene el run #35 en verde.

## Eventos

- 2026-12-10: Sprint 16.1 iniciado — rework de SCRUM-075, SCRUM-076, SCRUM-077
- 2026-12-11: CI verde (7/7) sobre `bede982` tras corregir `Idempotency-Key` faltante en
  `test_webhooks.py` (2 llamadas) y `test_transition_guard.py` (2 llamadas), omitidas por
  el barrido de SCRUM-077. Suite local: 227 passed, 1 skipped, 0 failed.
- 2026-12-11: Re-review de QA con registro completo. SCRUM-075 y SCRUM-077 aprobados;
  SCRUM-076 → `blocked` por ACs no verificables. **Sprint NO cerrado.**
- 2026-12-11: Eduardo elige opción B. Corregidos los 4 `target` de AC de SCRUM-076 y la
  referencia a la migración; `desc` sin cambios. QA-2: 4/4 ACs PASSED vía
  `criterion_executor`. SCRUM-076 → `done` + APPROVED. 3/3 tickets aprobados.
- 2026-12-14: **Sprint 16.1 CERRADO.** Run #35 Success (7/7 obligatorios) sobre el commit
  de cierre `601bc3f`. Las 3 condiciones de cierre cumplidas: 3/3 tickets `done` con
  aprobación de QA con registro completo (inicio, fin, comando exacto), CI obligatorio en
  verde sobre el commit de cierre, y link registrado.

## Cierre

**Sprint 16.1 cerrado el 2026-12-14** sobre el commit `601bc3f`.

Los 3 tickets de rework (SCRUM-075, SCRUM-076, SCRUM-077) quedaron `done` y aprobados
con registro de QA completo. Ningún test ni criterio de aceptación fue debilitado para
poner el CI en verde: los dos arreglos de esta etapa fueron (a) agregar el header
`Idempotency-Key` que faltaba en 4 llamadas de test omitidas por el barrido de SCRUM-077,
y (b) corregir el `target` de los 4 ACs de SCRUM-076 para que apuntaran a los nombres
reales de clase, dejando los `desc` byte-idénticos.

Queda abierto, sin bloquear el cierre, el seguimiento sobre `/verify` descrito arriba.
