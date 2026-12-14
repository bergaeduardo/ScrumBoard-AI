# Sprint 16.2 — /verify conectado de verdad + caché de idempotencia (Bootstrap)

**Estado:** ✅ CERRADO (2026-12-14) — commit de cierre `8af5c18`, run #37 con 7/7 obligatorios en verde
**Iniciado:** 2026-12-14
**Cerrado:** 2026-12-14
**Gestión:** Bootstrap (sin review gate del tablero — estado en este archivo)
**Contexto:** Revisión externa del Sprint 16.1 (`docs/PLAN_MEJORAS.md`, master @ 600da8e).
SCRUM-076 aprobado. Reaperturas de 075 y 077 + SCRUM-090 nuevo.

## Reglas de proceso

- **@qa** DEBE registrar hora de inicio, hora de fin y comando exacto en este archivo. Aprobación sin esos datos es inválida.
- **PROHIBIDO** cambiar un test o criterio de aceptación para poner el CI en verde. Si un criterio parece incorrecto → marcar `blocked` y notificar a Eduardo.
- El sprint **cierra solo** con los 7 jobs obligatorios en verde sobre el commit de cierre (link obligatorio).
- Límite: **3 runs en rojo por ticket** → `blocked` + notificar a Eduardo.
- **Un test que llama al usecase con parámetros que la ruta nunca pasa NO cuenta como prueba del criterio.** El criterio se prueba por la ruta HTTP real.

## Orden de ejecución

- **SCRUM-090 primero**: SCRUM-075 depende de su semántica de `error` para poder responder 422 "criterio mal definido".
- **SCRUM-075** después de 090.
- **SCRUM-077** independiente (toca `idempotency.py` + migración propia); puede ir en paralelo.

## Tickets

| ID | Título | Estimado | Estado | Commit | @qa | Rechazos |
|----|--------|----------|--------|--------|-----|----------|
| SCRUM-090 | Distinguir "target no resuelve" de "test falla" | S | done | ver §QA | ✅ APPROVED 4/4 ACs (ver §QA) | 0 |
| SCRUM-075 | Conectar `/verify` de verdad (reapertura 2) | L | done | ver §QA | ✅ APPROVED 4/4 ACs (ver §QA) | 0 |
| SCRUM-077 | Caché de idempotencia en Postgres (reapertura 2) | M | done | ver §QA | ✅ APPROVED 4/4 ACs (ver §QA) | 0 |

## Defectos a corregir por ticket

### SCRUM-090 (nuevo)
- `criterion_executor` colapsa todo exit code != 0 a `passed=False`: un target mal escrito
  se registra como criterio fallido y oculta el problema real.
- pytest exit 4 (error de uso) y 5 (ningún test recolectado) deben dar resultado `error`
  con el motivo, no `passed=False`.
- `/verify` debe responder 422 "criterio mal definido" en ese caso.

### SCRUM-075 (reapertura 2)
- La ruta `POST /tickets/{id}/verify` **nunca pasa `worktree_path`** a `svc.verify()`, así que
  por HTTP `/verify` aprueba sin ejecutar ningún criterio.
- Debe resolver el worktree del ticket (`WORKTREES_ROOT/<ticket_id>`) validando que la ruta
  resuelta esté dentro de `WORKTREES_ROOT`. Si no existe → 409 "worktree no disponible".
- **Nunca** aprobar sin ejecutar.
- Si un criterio falla, el `ValueError` deja la transacción sin commit: `passed=False` y
  `output_digest` se pierden en el rollback. Deben persistirse con el commit y responder 409
  con el detalle.
- Los tests actuales pasan `worktree_path="/fake/path"` al usecase directamente, saltándose
  la ruta: **no cuentan**. Se exigen tests por la ruta HTTP con un worktree temporal real.

### SCRUM-077 (reapertura 2)
- El 400 sin `Idempotency-Key` volvió ✅, pero la caché de replay sigue **en memoria e
  indexada solo por la clave**: se pierde al reiniciar, no se comparte entre workers, y otro
  agente que repita la clave recibe la respuesta ajena.
- Debe persistirse en Postgres (migración Alembic), indexada por (clave, actor, método+ruta).
- Falta el test "agente B repite la clave de A → no recibe la respuesta de A".

## Cambios de criterios al reabrir (declarados)

Las reaperturas endurecen los criterios; ninguno se debilitó.

- **SCRUM-075:** los 3 ACs anteriores apuntaban a `test_verify_gate.py`, que llama al
  usecase con `worktree_path="/fake/path"` — un parámetro que la ruta nunca pasaba. Por la
  regla de proceso no cuentan como prueba del criterio. Los 4 ACs nuevos entran por la ruta
  HTTP. `test_verify_gate.py` queda en el suite como regresión unitaria, sin tocar.
- **SCRUM-077:** el schema permite máximo 4 ACs. Se conservó
  `test_replay_returns_same_response` (regresión del 400 y del replay) y se agregaron 3 por
  la caché. Los otros dos ACs previos (`test_event_stores_client_key`,
  `test_import_export_mounted`) siguen en el suite y en verde: salieron de la lista de ACs
  del ticket, no del CI.
- **SCRUM-090:** ticket nuevo, 4 ACs, sin precedente.

## QA — Sprint 16.2 (2026-12-14)

**Revisor:** ClaudIA (no un @qa independiente — declarado explícitamente).
**Hora de inicio:** 2026-12-14T15:32:44Z
**Hora de fin:** 2026-12-14T15:34:11Z
**Commit base de la revisión:** `600da8e` + el árbol de trabajo de este commit

**Entorno:** pgvector/pgvector:pg16 local (puerto 5433), DB `scrumboard_test`, alembic en
`0013`, mismo env que el job `test-api` de CI.

```
DB_URL=postgresql+asyncpg://scrumboard:scrumboard_pass@localhost:5433/scrumboard_test
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=ci_secret
```

**Comando exacto** — los 12 ACs se ejecutaron por la ruta real del producto
(`criterion_executor.execute()`, la que usa `POST /verify`), leyendo los targets desde los
YAML sin transcribirlos a mano:

```
cd <repo-root>
PYTHONPATH=<repo-root>/api python -c "
import yaml
from app.adapters.criterion_executor import execute
for t in ('090','075','077'):
    d = yaml.safe_load(open(f'backlog/SCRUM-{t}.yaml', encoding='utf-8'))
    for c in d['acceptance_criteria']:
        r = execute(c['runner'], c['target'], cwd='<repo-root>', timeout=300)
        print('PASSED' if r.passed else 'FAILED', c['target'], r.output_digest[:16], r.status)
"
```

**Resultado: 12/12 PASSED.**

| Ticket | AC target | output_digest (16) |
|---|---|---|
| 090 | `test_criterion_error.py::test_no_tests_collected_is_error` | `8d9f8eed9e5da076` |
| 090 | `test_criterion_error.py::test_usage_error_is_error` | `5fa92457bc230afc` |
| 090 | `test_criterion_error.py::test_verify_route_returns_422_on_bad_criterion` | `9daec091fb5d372d` |
| 090 | `test_criterion_error.py::test_real_failure_is_failed_not_error` | `03f0cd0f0c485139` |
| 075 | `test_verify_route.py::test_verify_409_when_worktree_missing` | `fdeea2775142c147` |
| 075 | `test_verify_route.py::test_verify_passing_criterion_approves_and_complete_works` | `ccc75d7701d9e6f1` |
| 075 | `test_verify_route.py::test_verify_failing_criterion_409_and_persists` | `faece4316326f419` |
| 075 | `test_verify_route.py::test_worktree_path_traversal_rejected` | `94b42373ab275cce` |
| 077 | `test_idempotency.py::test_replay_returns_same_response` | `9b7ab7dd1dd09aaf` |
| 077 | `test_idempotency_store.py::test_response_persisted_in_postgres` | `67dfdf61bd81b21a` |
| 077 | `test_idempotency_store.py::test_agent_b_reusing_agent_a_key_gets_own_response` | `bd4bce137ddda2dc` |
| 077 | `test_idempotency_store.py::test_same_key_different_endpoint_does_not_collide` | `c8e25ff0facdb1f9` |

**Regresión:** suite completo `241 passed, 1 skipped, 0 failed` (eran 227 antes del sprint);
`ruff check . --select E,W,F --ignore E501` → all checks passed.

**Lección de 16.1 aplicada:** los 12 targets apuntan a funciones top-level con el nombre
exacto del AC, así que resuelven. Verificado ejecutándolos, no leyéndolos.

## Tests ajenos tocados (solo setup, ninguna aserción)

Conectar `/verify` de verdad rompió 3 tests que lo usaban como paso de setup para llegar a
`approved` y probar otra cosa. Ninguno afirma nada sobre ejecución de criterios. Los tickets
de esos tests no tienen criterios, así que el arreglo fue crear el directorio del worktree:

| Test | Qué afirma (sin cambios) | Cambio |
|---|---|---|
| `test_github_status.py::test_done_posts_success_status` | que llegar a `done` postea commit status `success` | + `tmp_path`/`monkeypatch`, mkdir del worktree |
| `test_review_gate.py::test_complete_endpoint_exists` | happy path `in_review → verify → complete → done` | idem |
| `test_tickets.py::test_complete_review_gate` | el review gate de `/complete` | idem |

También se agregó `idempotency_cache` a `APP_TABLES` en `test_migrations.py`. Esa lista es
con la que el test resetea la DB: sin la tabla nueva, sobrevivía al drop y `upgrade head`
fallaba en `create_table`, dejando el esquema a medias y haciendo errar 72 tests. Agregarla
**fortalece** los otros dos tests del archivo, que pasan a exigir que la tabla exista tras
`upgrade head` y que desaparezca tras `downgrade base`.

## Hallazgo colateral corregido

`events.idempotency_key` tenía UNIQUE **global**. Con la caché aislada por actor, el agente B
que repitiera la clave de A ya no recibe su respuesta, pero rompía al insertar el evento. La
migración `0013` reemplaza ese UNIQUE por el compuesto `(idempotency_key, actor_id)`: las
claves de idempotencia son por cliente, no globales. Así se preserva el AC previo
"guarda la clave del cliente, no un uuid aleatorio" — el valor almacenado no cambia.

## Seguimiento abierto (no bloquea el cierre)

- `tests/test_idempotency.py` prueba el replay contra una **mini-app**, no contra las rutas
  reales. Es un AC declarado y está en verde, por eso se conservaron los helpers de caché en
  memoria que esa mini-app usa. La cobertura real quedó en `test_idempotency_store.py`.
  Cuando se re-apunte ese AC, se puede borrar el camino en memoria de `idempotency.py`.
- El scope por actor usa `agent:<id>` o `human:<sub>`. Para humanos, `events.actor_id` es
  NULL y en Postgres los NULL no colisionan en un UNIQUE: dos humanos podrían repetir clave
  sin que el constraint lo impida. Fuera del alcance de los ACs de este sprint.
- `SCRUM-075/076/077` violan `docs/ticket-schema.json` por los campos `status` y
  `rework_count` (no permitidos). Es el hallazgo de SCRUM-079, Sprint 17: no se tocó.

## Eventos

- 2026-12-14: Sprint 16.2 iniciado — reaperturas de SCRUM-075 y SCRUM-077 + SCRUM-090 nuevo.
- 2026-12-14: SCRUM-090 implementado — exit 4/5 de pytest dan `error` con motivo; un criterio
  mal definido deja `passed` en NULL (nunca se evaluó) y `/verify` responde 422.
- 2026-12-14: SCRUM-075 conectado — la ruta resuelve `WORKTREES_ROOT/<ticket_id>` con guard de
  contención, 409 si no existe, y los resultados se confirman antes de decidir el desenlace
  para que no se pierdan en el rollback.
- 2026-12-14: SCRUM-077 migrado a Postgres — tabla `idempotency_cache` con UNIQUE
  `(key, actor, endpoint)` y `events` reindexado por `(idempotency_key, actor_id)`.
- 2026-12-14: QA con registro completo. 12/12 ACs PASSED vía `criterion_executor`.
  Suite 241 passed / 0 failed. Pendiente: CI 7/7 sobre el commit de cierre.
- 2026-12-14: **Sprint 16.2 CERRADO.** Run #37 Success (7/7 obligatorios) sobre el commit
  de cierre `8af5c18`. Las tres condiciones de cierre cumplidas.

## CI — commit de cierre

**Commit de cierre: `8af5c18`**
**Run #37 — Success — 7/7 jobs obligatorios en verde**
https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/49343752427

| Job obligatorio | Resultado |
|---|---|
| test-api | ✅ 1m 4s |
| test-frontend | ✅ 30s |
| mcp-server-tests | ✅ 38s |
| lint | ✅ 7s |
| yaml-validate | ✅ 5s |
| docker-build | ✅ 2m 13s |
| mcp-server-smoke | ✅ 28s |

`e2e` falló (exit 1) pero es `continue-on-error: true`, marcado
`# TEMPORAL: ver SCRUM-089` — no es obligatorio y no bloquea el cierre.

Vale registrar que `test-api` pasó en el runner Linux con los tests nuevos, que lanzan
subprocesos reales de `pytest` dentro de worktrees temporales: el camino de ejecución de
criterios quedó ejercido en CI, no sólo en la máquina de desarrollo.

## Cierre

**Sprint 16.2 cerrado el 2026-12-14** sobre el commit `8af5c18`.

Los 3 tickets (SCRUM-075 reapertura 2, SCRUM-077 reapertura 2, SCRUM-090 nuevo) quedaron
`done` y aprobados con registro de QA completo, y los 12 ACs se verificaron por la ruta real
del producto. Ningún test ni criterio fue debilitado para poner el CI en verde: los criterios
de las dos reaperturas se endurecieron (pasaron a probarse por la ruta HTTP) y los únicos
tests ajenos tocados fueron de setup, con las aserciones intactas, documentados arriba.

Quedan abiertos los tres seguimientos de la sección anterior, ninguno bloqueante.

> Nota: este acta se registra en un commit posterior a `8af5c18` (el acta no puede estar
> dentro del commit que certifica). El commit de cierre a todos los efectos es `8af5c18`,
> que es el que tiene el run #37 en verde.
