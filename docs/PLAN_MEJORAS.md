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
| 15.2 | Cierre real de 072 y bug de 073 (ver abajo) | 072, 073 |
| 16 | Review gate íntegro | 074, 075, 076, 077, 078 |
| 17 | Calidad, CI y operación | 079, 080, 081, 082, 083 |

Orden crítico: 069 → 071 → 072 → 074 → 075/076 → 077 → 078. 070, 073, 079 y 081 pueden ir en paralelo (no comparten archivos).

## Cómo ejecutarlo con OpenClaw
- **Sprints 15–16 en modo bootstrap** (como el Sprint 0): estado en `backlog/_sprintN_status.md` y review gate aplicado por OpenClaw, porque el tablero actual permite saltarse el gate.
- **Desde el Sprint 17, dogfooding**: el tablero gestiona sus propias mejoras vía MCP, con una instancia "de gestión" fijada a un tag estable (`v1.1-gate`), separada del checkout donde trabajan los agentes, y un token por agente.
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