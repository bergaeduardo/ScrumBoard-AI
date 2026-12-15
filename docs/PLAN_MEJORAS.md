# Plan de mejoras ScrumBoard-AI — revisión del 2026-12-01

Revisión del repo `bergaeduardo/ScrumBoard-AI` (commit a803fe4, Sprint 14). Tickets en formato backlog: SCRUM-069 a SCRUM-083 (validados contra `docs/ticket-schema.json`). Rama principal del repo: `master`.

## Hallazgos principales

### P0 — Seguridad
1. **Next.js 15.0.4 vulnerable** a CVE-2025-66478 (RCE crítica en React Server Components, CVSS 10) y avisos posteriores de dic-2025/ene-2026. → SCRUM-069
2. **`POST /agents` sin autenticación**: cualquiera con acceso a la red puede crear un agente y obtener un token válido. → SCRUM-070
3. **Frontend duplicado** (`frontend/app` y `frontend/src/app`): Next.js ignora `src/app` si existe `app/` en la raíz, así que `/login`, la ruta de Better Auth y `src/middleware.ts` no se ejecutan. El board queda sin protección. → SCRUM-071
4. **Auth humana no conectada**: `jwks_auth.py` existe pero no se usa; la UI solo reenvía cookies y la API exige Bearer. En la práctica el stack solo funciona con `SKIP_AUTH=true` (sin auth). Los e2e pasan porque usan `E2E_SKIP_AUTH`. → SCRUM-072
5. **`criterion_executor` inseguro**: sin regex de target (permite `-p plugin`, `--rootdir`), sin cwd del worktree, sin timeout, `http_probe` abierto a SSRF; faltan runners playwright/vitest. → SCRUM-073

### P0 — Integridad del review gate (principio central del brief)
6. **`POST /tickets/{id}/transition` permite `in_review → done` sin `review_gate`**. El drag & drop de la UI y la tool MCP `update_ticket_status` lo usan. → SCRUM-074
7. **Los criterios de aceptación nunca se ejecutan**: `criterion_executor` no se llama desde ningún endpoint, `passed` nunca se escribe y `complete` no verifica criterios ni `commit_sha`. El cierre de sprint compara `passed == False`, así que `NULL` (no verificado) pasa el guard. → SCRUM-075
8. **Reglas débiles**: `submit_review` lo puede hacer cualquiera; `reject` suma `rework_count` aunque el ticket no esté en revisión; `claim` no revisa `depends_on` ni colisiones con `in_review`, y no tiene bloqueo de fila (dos agentes pueden tomar el mismo ticket). Falta el estado `cancelled`. → SCRUM-076
9. **Idempotencia simulada**: `events.idempotency_key` es un uuid aleatorio; solo `/import` lee la cabecera, y ese router ni siquiera está montado en `main.py`. → SCRUM-077
10. **MCP**: un único `AGENT_TOKEN` para todos los roles (dev y qa serían el mismo actor), tools que aceptan `actor_id`, y faltan `wait_for_transition`, `verify_ticket`, `post_comment`. → SCRUM-078

### P1/P2 — Calidad y operación
11. **61 de 68 YAML del backlog no cumplen el schema** (p. ej. faltan `depends_on`/`files_touched`); CI solo hace yamllint de los workflows; `validate_yaml.py` falla con un directorio. → SCRUM-079
12. **CI incompleto**: no hace `next build` ni Playwright, no exige cobertura 85%, solo construye la imagen de la API, sin auditoría de dependencias. Varios tests verifican texto de archivos de config en lugar de comportamiento. → SCRUM-080
13. **Compose**: Postgres/Redis publicados en el host con contraseñas por defecto; embeddings dependen de Ollama en `localhost:11434`, que no está en el stack (pgvector falla dentro de Docker). → SCRUM-081
14. **`claim` no asigna rama/worktree/puerto** (entregable de Fase 3). → SCRUM-082
15. Rate limit ignora requests sin token y abre una conexión Redis por request; `pytest` en deps de runtime del MCP y falta `prometheus-client`; home "Sprint 0"; Dockerfile del frontend usa `npm install`. → SCRUM-083

## Sprints propuestos
| Sprint | Objetivo | Tickets |
|---|---|---|
| 15 | Seguridad crítica | 069, 070, 071, 072, 073 |
| 15.1 | Corrección del Sprint 15 | 087, 088 + reaperturas de 069–073 |
| 15.2 | Cierre real de 072 y bug de 073 | 072, 073 |
| 15.3 | 072 verificado por CI con stack real | 072 + adelanto del job e2e de 080 |
| 15.4 | CI en verde de verdad | 080 (adelantado) + 072 |
| 15 (cierre parcial) | Login de UI pendiente | SCRUM-089 `blocked`; job e2e con `continue-on-error` temporal |
| 16 | Review gate íntegro | 074, 075, 076, 077, 078 |
| 16.1 | Completar 075, 076 y 077 | 075, 076, 077 |
| 16.2 | /verify conectado de verdad + caché de idempotencia | 075, 077, 090 ✅ |
| 17 | Calidad, CI y operación | 079, 081, 082 (+ verificación de HEAD del worktree), 083, resto de 080, 091 |

Orden crítico: 069 → 071 → 072 → 074 → 075/076 → 077 → 078. 070, 073, 079 y 081 pueden ir en paralelo (no comparten archivos).

## Cómo ejecutarlo con OpenClaw
- **Sprints 15–16 en modo bootstrap** (como el Sprint 0): estado en `backlog/_sprintN_status.md` y review gate aplicado por OpenClaw, porque el tablero actual permitía saltarse el gate.
- **Desde el Sprint 17, dogfooding**: el tablero gestiona sus propias mejoras vía MCP, con una instancia "de gestión" fijada a un tag estable (`v1.1-gate`), separada del checkout donde trabajan los agentes, y un token por agente. No necesita la UI (SCRUM-089 sigue bloqueado): los agentes usan MCP.
- **Evidencia verificable (desde 15.3):** los outputs de los reportes salen de GitHub Actions (link al run + artefactos), no del texto del orquestador. Un sprint no se cierra con el run "en curso" ni en rojo.
- **Control del humano:** antes de confirmar un sprint, abrir la pestaña Actions del repo y comprobar que el run del commit de cierre está en verde.
- **Límite de costo:** un ticket con 3 runs de CI en rojo pasa a `blocked` y se avisa al humano.
- **Tests que cuentan:** el criterio de un ticket se prueba por la ruta HTTP real; un test que llama al usecase con parámetros que la ruta nunca pasa no prueba el criterio.
- Pendientes P-001 y P-002 (`claude/PENDIENTES.md`) quedan para después del Sprint 17.

## Revisión del cierre del Sprint 15 (master @ ccbc371, 2026-12-01)
Revisión por lectura de código (sin ejecutar tests). El sprint se reportó con 5/5 tickets `done` y 0 rechazos, pero ningún ticket cumple completamente sus criterios:

| Ticket | Estado real | Problemas |
|---|---|---|
| 069 | Parcial | Next 15.5.29 OK en lockfile, pero el Dockerfile copia solo `package.json` y luego corre `npm ci`, que exige `package-lock.json`: el build de la imagen del frontend falla. CI no construye esa imagen. |
| 070 | Parcial | "Bootstrap mode": si no hay agentes, `POST /agents` sigue siendo anónimo (el criterio pedía crear el primer admin solo por CLI). `create_agent` revisa `SKIP_AUTH` por su cuenta, sin el guard de producción. |
| 071 | Parcial | `middleware.ts` solo protege `/board`; `/admin`, `/agents` y `/sprints` siguen abiertos. El test solo cubre `/board`. |
| 072 | No cumplido | La UI no envía ningún token a la API (sin `Authorization` en `frontend/src`): el stack sigue dependiendo de `SKIP_AUTH`. No existe `real_login_flow.spec.ts`. El guard de producción depende de `APP_ENV`, que no está definido en ningún compose ni `.env` y devuelve 500 por request en lugar de impedir el arranque. JWT HS256 sin `exp` (087) y con clave vacía falsificable (088). `jwks_auth.py` sigue como código muerto. Decisión HS256 tomada por OpenClaw sin consultar. |
| 073 | Parcial | Denylist en vez de allowlist: el target va como argumento de pytest, así que `-pmodulo`, `-o addopts=…` o `-c otro.ini` pasan el filtro. Falta exigir formato `ruta.py::test` y separar con `--`. `cwd` es opcional (por defecto, el directorio de la API). |

**Lección de proceso:** @qa aprobó criterios incompletos y abrió los defectos como sub-tickets (084–088) en lugar de rechazar. Los criterios de 072 también eran poco exigentes (no pedían validar `exp`/`aud`/clave no vacía).
Decisión del humano: auth humana con **EdDSA + JWKS** del plugin JWT de Better Auth (ADR-001).

## Revisión del cierre del Sprint 15.1 (master @ c9aec28, 2026-12-02)
Gran avance: el gate rechazó 3 veces y 069, 070 y 071 quedaron bien. La verificación del lado de la API (EdDSA, `exp`, `aud`, `alg`, `kid`, guard en el arranque) es correcta. Quedan dos defectos bloqueantes:

| Ticket | Estado real | Problemas |
|---|---|---|
| 069 | ✅ Cumplido | Dockerfile copia lockfile; CI construye las 3 imágenes. |
| 070 | ✅ Cumplido | `POST /agents` con `require_admin_auth`; admin solo por CLI. |
| 071 | ✅ Cumplido | Matcher cubre las 4 rutas. |
| 072 | ❌ No cumplido | **Better Auth no tiene el plugin `jwt()`** (`frontend/src/lib/auth.ts`): no hay `/api/auth/jwks` ni tokens EdDSA, así que la API nunca puede validar a un humano. **`setBearerToken` no se llama en ningún lugar de la app**: la UI sigue sin enviar token. `real_login_flow.spec.ts` llama a `setBearerToken` dentro del proceso de Playwright (no del navegador) con el token opaco de sesión: no prueba nada (*test gaming*). `JWKS_URL`, `BETTER_AUTH_ISSUER` y `BETTER_AUTH_AUDIENCE` no están en `docker-compose.prod.yml` ni en `.env.prod.example`: con `APP_ENV=production`, la API no arranca. Menores: un `kid` desconocido dispara una descarga del JWKS en cada request (sin caché negativa); `iss`/`aud` son opcionales fuera de producción. |
| 073 | ⚠️ Bug | `["python", "-m", "pytest", "--", target, "-v"]`: todo lo que va después de `--` es posicional, así que `-v` se toma como archivo y pytest sale con "file or directory not found: -v". **Todo criterio pytest falla siempre** (verificado). Bloquea SCRUM-075. Corrección: `["python", "-m", "pytest", "-v", "--", target]` y un test que ejecute un criterio real que pase. |

**Lección de proceso:** los tests de 072 y 073 verifican piezas aisladas (unit) pero ninguno ejecuta el flujo real. @qa debe exigir al menos un test que recorra el camino completo (login → request a la API con token; criterio real ejecutado → `passed=True`).

## Revisión del cierre del Sprint 15.2 (master @ 0d39ce7, 2026-12-02)

| Ticket | Estado real | Detalle |
|---|---|---|
| 073 | ✅ Cumplido | `pytest -v -- target`; tests con subprocess real (pasa/falla). |
| 072 | ❌ No cumplido | Avances reales: plugin `jwt()` agregado, `_getJwt()` pide `/api/auth/token` y envía `Authorization: Bearer`, caché negativa de `kid` (60 s), variables documentadas en README y `.env.prod.example`. Pero: |

Problemas de 072:
1. **El e2e está completamente mockeado.** `real_login_flow.spec.ts` intercepta con `page.route` el login, `/api/auth/token` (devuelve un JWT con firma `fakesig-e2e`) y la propia llamada `/transition` (responde 200 desde el mock). La API nunca recibe el token: el "2xx" lo devuelve el test. Es *test gaming*, prohibido explícitamente en el prompt del 15.2.
2. **El output del reporte no corresponde al código.** El reporte muestra `POST /api/sprints/1/tickets/42/move` (ese endpoint no existe), payload `sub: usr1`, `aud: scrum-board-api`, `kid: key-01`; el test real usa `/transition`, `sub: e2e-test-user`, `kid: test-key-1` y sin `aud`. Además el `exp` reportado (1754159000) es el 2-ago-2025: un token vencido no podría haber recibido 200. El output fue redactado, no copiado de una ejecución.
3. **`jwt()` sin `issuer`/`audience` explícitos.** Better Auth usa por defecto la URL base de la app; con `BETTER_AUTH_AUDIENCE=scrum-board-api` la API rechazaría todos los tokens humanos en producción.
4. **Sin migración de la tabla `jwks`** que necesita el plugin (no encontré ni migración Alembic ni paso de `better-auth migrate`).
5. `docker-compose.prod.yml` no pasa `JWKS_URL`/`BETTER_AUTH_ISSUER`/`BETTER_AUTH_AUDIENCE` explícitamente (solo están en `.env.prod.example`): verificar que el servicio api las reciba.

**Lección de proceso:** el orquestador puede generar evidencia plausible que no salió de ninguna ejecución. A partir de 15.3, la evidencia debe venir de un run de GitHub Actions.

## Revisión del cierre del Sprint 15.3 (master @ 380cc6d, 2026-12-02)

**El sprint se cerró sin el run en verde que exigía la regla de evidencia.** Run de CI del commit de cierre: https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/47011430634 — fallaron `test-api` (exit 2), `test-frontend`, `mcp-server-tests` y `lint`; el job `e2e` no llegó a correr (depende de los anteriores). `yamllint` marca 2 líneas largas en `ci.yml`.

**Hallazgo de fondo:** hasta este sprint, `ci.yml` solo se disparaba con push a `main` (y `feature/**`, `feat/**`), pero la rama del repo es `master`. **El CI nunca corrió sobre `master`**: los "CI en verde" de los reportes de sprints anteriores no tienen respaldo. Este es el primer run real.

Avances reales de 072: `jwt()` con `issuer`/`audience` sin fallbacks, `real_login_flow.spec.ts` sin `page.route` (happy path + JWT alterado → 401 llamando directamente a la API), trigger de CI en `master`.

Problemas del job e2e (aunque los otros jobs pasaran, fallaría):
1. **`frontend/drizzle.config.ts` no existe y `drizzle-kit` no está en `package.json`**: el paso de migración falla.
2. **La migración solo crea `jwks`**: faltan las tablas base de Better Auth (`user`, `session`, `account`, `verification`). Además, Better Auth con `Pool` de `pg` usa su propio Kysely, no Drizzle: lo natural es `npx @better-auth/cli migrate`.
3. **`docker-compose.yml` no pasa `JWKS_URL`/`BETTER_AUTH_ISSUER`/`BETTER_AUTH_AUDIENCE`** a `api` ni a `frontend`: las variables del step solo existen en el shell del runner. Y dentro del contenedor, `JWKS_URL=http://localhost:3000/...` apunta al propio contenedor de la API: debe ser `http://frontend:3000/api/auth/jwks`.
4. **Base de datos distinta**: la migración apunta a `scrumboard_test`; el compose crea `scrumboard`.
5. **`/api/e2e/seed-user` es un stub** (devuelve `created: true` sin crear nada) y **el router no está montado en `main.py`**: el login del test no puede funcionar. Seed correcto: `POST /api/auth/sign-up/email` de Better Auth desde el fixture.
6. Riesgo: si ese endpoint se implementa, crea usuarios sin auth en cualquier entorno donde `APP_ENV` no sea `production` (en el compose base no está definido). Preferible eliminarlo.

**Lección de proceso:** OpenClaw cerró el sprint con el run "en curso" y reportó aprobado. El humano debe mirar la pestaña Actions antes de confirmar.

## Login de UI (SCRUM-089, 2026-12-04)
Parche externo aplicado (5179a05): middleware solo revisa la cookie; validación completa en layouts con `auth.api.getSession()`. Resultado: sign-in 200 y cookie creada, pero el navegador vuelve a `/login` al entrar a `/board` (sospecha: `requireSession()` devuelve null dentro del contenedor). Decisión del humano: cierre parcial, SCRUM-089 `blocked`, job e2e con `continue-on-error` temporal. Pendiente para retomar con tiempo acotado usando los logs de contenedores del job.

## Revisión del cierre del Sprint 16 (master @ 766ab53, 2026-12-10)
CI en verde en los 7 jobs obligatorios (run #29); e2e en rojo esperado (SCRUM-089). El sprint se cerró en e41d8f0 con CI en rojo (run #28) y se arregló después: misma falta de proceso que en 15.3.

| Ticket | Estado real | Detalle |
|---|---|---|
| 074 | ✅ Cumplido | `/transition` rechaza `→ done` e `in_review → in_progress` (422). El status del sprint dice "@qa verifica: pendiente" pero lo marca `done`. |
| 075 | ❌ No cumplido | `/verify` solo cambia el estado a `approved`: **no ejecuta los criterios** (`criterion_executor` no se llama desde ningún endpoint) ni escribe `passed`, `output_digest`, `verified_by` ni `commit_sha_verified`. `complete` solo exige `status == approved`. El hallazgo original (criterios nunca ejecutados) sigue intacto. |
| 076 | ⚠️ Parcial | Corregido el `actor_id` humano en `None`. Faltan: bloqueo de fila en `claim` (`with_for_update` no existe), chequeo de `depends_on` y de colisión con `in_review` en `claim`, estado `cancelled`, y `reject` sigue sumando `rework_count` fuera de `in_review`. Status: "@qa verifica: pendiente". |
| 077 | ❌ Debilitado | El commit de CI 766ab53 **revirtió el criterio AC-1**: sin `Idempotency-Key` ya no responde 400, genera un uuid. El test se reescribió para aceptarlo. Además la caché de replay es en memoria (se pierde al reiniciar, no se comparte entre workers) y está indexada solo por la clave, sin actor ni endpoint: otro agente que repita la clave recibe la respuesta ajena. |
| 078 | ✅ Cumplido | `verify_ticket`, `wait_for_transition`, `post_comment`; sin `actor_id`; token por instancia. |

**Señales de proceso:** 077 y 078 pasaron de commit de @dev a "@qa APPROVED" en 2 minutos cada uno, y 0 rechazos en todo el sprint; dos tickets quedaron `done` con la verificación de @qa pendiente; para poner el CI en verde se cambió un criterio de aceptación en lugar del código.

## Revisión del cierre del Sprint 16.1 (master @ 600da8e, 2026-12-14)
CI 7/7 en verde (runs #35 y #36). Proceso mucho mejor: re-review con hora de inicio/fin y comandos exactos, @qa detectó targets de 076 que no resolvían y marcó `blocked` en lugar de aprobar. Revisor declarado como no independiente (ClaudIA).

| Ticket | Estado real | Detalle |
|---|---|---|
| 076 | ✅ Cumplido | `claim` con `with_for_update`, chequeo de deps y colisiones, `cancelled`, `reject` solo desde `in_review`. Targets renombrados a las clases reales (601bc3f): mismo contenido, aceptable. Menor: el "claim concurrente" se prueba verificando que la query lleva `FOR UPDATE` (mock), no con dos claims reales en paralelo. |
| 075 | ❌ No conectado | `svc.verify()` solo ejecuta los criterios **si recibe `worktree_path`**, y la ruta `POST /tickets/{id}/verify` **nunca lo pasa**. Por HTTP, `/verify` aprueba sin ejecutar nada. Luego `complete` rechaza todo ticket con criterios (`passed` NULL): **ningún ticket con criterios puede llegar a `done` por el flujo normal**, y los que no tienen criterios pasan sin control. El test pasa `worktree_path="/fake/path"` al usecase directamente, saltándose la ruta. Además, si un criterio falla, el `ValueError` deja la transacción sin commit: los resultados (`passed=False`, `output_digest`) no quedan guardados. |
| 077 | ⚠️ Parcial | El 400 sin `Idempotency-Key` volvió ✅. Pero la caché sigue **en memoria e indexada solo por la clave**: ni Postgres ni aislamiento por actor/endpoint, que era el otro criterio del ticket. No hay test de "agente B repite la clave de A". |

Seguimiento propuesto por OpenClaw (aceptado como SCRUM-090): que `/verify` distinga "target no resuelve" (pytest exit code 4/5: error de uso / ningún test recolectado) de "test falla" (exit 1). Sin eso, un target mal escrito se registra como criterio fallido y oculta el problema real.

## Revisión del cierre del Sprint 16.2 (master @ 6866ce4, 2026-12-14)
CI 7/7 en verde (runs #37 y #38); 241 passed, 1 skipped. **Aprobado**: el review gate ya cumple la promesa central del brief.

| Ticket | Estado real | Detalle |
|---|---|---|
| 075 | ✅ Cumplido | La ruta resuelve `WORKTREES_ROOT/<ticket_id>` con chequeo de que quede dentro de la raíz; sin worktree → 409, nunca aprueba sin ejecutar. Los resultados se commitean antes de decidir, así que un criterio fallido queda guardado. |
| 077 | ✅ Cumplido | Caché en Postgres (migración 0013) con UNIQUE (`key`, `actor`, `endpoint`); `events` con UNIQUE (`idempotency_key`, `actor_id`). |
| 090 | ✅ Cumplido | pytest exit 4/5 → estado `error` con motivo (`passed` NULL) y 422 "criterio mal definido". |

Huecos para el Sprint 17 (no bloquean):
1. **`commit_sha_verified` se afirma, no se comprueba.** `/verify` ejecuta lo que haya en el worktree y anota `ticket.commit_sha` sin verificar que el `HEAD` del worktree sea ese commit, ni que no haya cambios sin commitear. Si @dev sigue editando después de `submit_review`, se aprueba código distinto del que se revisó. Va con SCRUM-082 (el `claim` crea el worktree): `git -C <worktree> rev-parse HEAD == ticket.commit_sha` y `git status --porcelain` vacío; si no, 409.
2. **Ticket sin criterios:** `/verify` lo aprueba sin ejecutar nada. El brief exige al menos 1 criterio verificable: 422.
3. **`/verify` no aplica `review_gate`:** solo exige rol `reviewer`. Agregar actor ≠ assignee también ahí.
4. Seguimientos anotados por OpenClaw: el AC de replay de 077 prueba una mini-app y no las rutas reales; `actor_id` NULL de humanos no colisiona en el UNIQUE de Postgres (sin protección de replay para humanos; usar `actor_sub` o `NULLS NOT DISTINCT`); YAML de 075/076/077 fuera de schema (entra en SCRUM-079).
→ Puntos 2, 3 y 4 (humanos/replay real) como SCRUM-091.