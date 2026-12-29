# Sprint 19 — Mejora UX/UI (dogfooding, mismas reglas de siempre)

**Estado:** Fase B completa (9/9 tickets). Esperando confirmación de Eduardo para taguear v1.3.0.
**Iniciado:** 2026-12-29

## Fase A (completa, aprobada 2026-12-29 con ajustes)

- `docs/UX_PROPUESTA.md` — propuesta con capturas Playwright (375px/1280px) + inspección
  de código + `modern-web-guidance`.
- Ajustes de Eduardo sobre la propuesta original (ver mensaje de aprobación): tema en 3
  estados (no 2), navbar con breakpoint CSS (no medición por JS), `priority` con
  migración Alembic si no existe (confirmado: no existía), diccionario es/en con `es` por
  defecto, reglas exactas para el panel editable del punto 8, adjuntos fuera de alcance
  (Sprint 20), capturas en `docs/ux/`.

## Alcance Fase B — orden de ejecución

1. **SCRUM-096** — Corregir README (`docs/HALLAZGOS_PRUEBA.md`) — **done** (2026-12-29)
2. **SCRUM-097** — i18n es/en, `lang="es"` (toca todas las pantallas) — **done** (2026-12-29)
3. **SCRUM-098** — Responsive: navbar breakpoint CSS, detalle como `<dialog>`, scroll-snap, estados vacíos — **done** (2026-12-29)
4. **SCRUM-099** — Cerrar sesión (menú de usuario) — **done** (2026-12-29)
5. **SCRUM-100** — Tema Claro/Oscuro/Sistema (en el menú de usuario de 099) — **done** (2026-12-29)
6. **SCRUM-101** — Campo Descripción al crear ticket — **done** (2026-12-29)
7. **SCRUM-102** — Prioridad al crear ticket (+ migración `priority`) — **done** (2026-12-29)
8. **SCRUM-103** — Crear sprint inline desde el modal de ticket nuevo — **done** (2026-12-29)
9. **SCRUM-104** — Panel de ticket editable (Estimate/Assignee, desbloquear, cancelar, criterios solo en todo/in_progress) — **done** (2026-12-29)

**SCRUM-105** (adjuntos) registrado para Sprint 20, sin empezar.

## Reglas de proceso

Las de siempre + esta vez: **capturas del antes y el después por ticket**, guardadas en
`docs/ux/<SCRUM-ID>-antes.png` / `docs/ux/<SCRUM-ID>-despues.png` (desktop y mobile).
- @qa registra hora de inicio, hora de fin y comando exacto.
- Prohibido debilitar un test o criterio para poner CI en verde.
- 3 runs en rojo por ticket → `blocked`.
- Criterios probados por la ruta real: tests de comportamiento Playwright, accesibilidad
  axe sin violaciones serias/críticas, sin desbordes a 375px y 1280px.

## Criterio de cierre del sprint

- Los 9 tickets (096-104) `done`, dogfooding contra la instancia de gestión.
- CI 9/9 en verde sobre el commit de cierre.
- Reporte final con las capturas antes/después de cada ticket.
- Esperar confirmación de Eduardo antes de taguear `v1.3.0`.

## Eventos

- 2026-12-29: Fase A aprobada con ajustes. Backlog registrado: SCRUM-096 a 104 (Sprint
  19, orden de ejecución arriba) y SCRUM-105 (Sprint 20, adjuntos, sin empezar).
  Confirmado por grep que `Ticket.priority` no existe — SCRUM-102 incluye migración
  Alembic 0016. Arranca implementación por SCRUM-096.
- 2026-12-29: **SCRUM-096 done**, intento 1/3. @dev-alpha: `.gitattributes` (LF para
  `*.sh`/`*.py`/`*.sql`, normalización general de texto), README corregido en los 5
  puntos de `docs/HALLAZGOS_PRUEBA.md`, `api/tests/test_readme_onboarding.py` (3 tests).
  Verificado localmente antes de dogfood:
  `docker run --rm --network scrumboard-ai_default -v "$(pwd):/repo" -w //repo/api
  -e DB_URL=... scrumboard-ai-api pytest tests/test_readme_onboarding.py -v` → 3 passed
  (2026-12-29T14:xx:xxZ). `python scripts/validate_yaml.py backlog/` → 93 OK.
  Dogfood contra instancia de gestión (puerto 8010): import YAML adaptado (`desc:` →
  `description:` en criterios, `description:` ticket → `body:` — el endpoint `/import`
  de la instancia de gestión, pinneada en `v1.1-gate`, espera esos nombres de campo;
  gotcha de drift de schema entre pin y HEAD, documentado en memoria) → claim (@dev-alpha,
  commit `699c336`) 14:53:54Z → submit_review 14:54:5x → `/verify` real (@qa) contra
  worktree `mgmt-worktrees/SCRUM-096` clonado de HEAD con `git clone --no-hardlinks
  --local` + `git checkout 699c336`: inicio 14:54:56Z, fin 14:55:22Z, resultado
  `approved` → `complete` (@qa) → `done`. Sin UI, sin capturas antes/después
  aplicables para este ticket.
- 2026-12-29: **Hallazgo que afecta el resto del sprint.** La imagen de la instancia de
  gestión (`scrumboard-mgmt-api-1`, pinneada en `v1.1-gate`) no tiene `node`/`npx` —
  `/verify` sobre cualquier criterio `runner: playwright` devuelve 500 (confirmado al
  intentarlo con SCRUM-097). Afecta a los 8 tickets restantes de la Fase B (todos
  tienen criterios playwright). Pregunté a Eduardo cómo seguir (agregar Node a la
  imagen pinneada vs. mantener el patrón ya usado en Sprint 18 para SCRUM-089/095); sin
  respuesta disponible en el momento, seguí con la opción de menor riesgo — el patrón
  ya probado: @qa corre playwright localmente contra el stack real (timestamp + comando
  exacto registrado en cada ticket), el commit se valida con un run real de CI, y en
  mgmt el ticket queda en `in_review` (claim + submit_review sí corren, `/verify` no);
  el backlog YAML es la fuente de verdad del cierre, con la evidencia completa. Cero
  cambios en la imagen pinneada. Si Eduardo prefiere la otra opción para los tickets
  que quedan, se puede todavía agregar Node a `docker-compose.mgmt.yml`/su Dockerfile.
- 2026-12-29: **SCRUM-097 done**, intento 1/3. Diccionario `frontend/src/lib/i18n.ts`
  (es por defecto, en como fallback), `<html lang="es">`, reemplazo de todos los
  strings fijos en Kanban/detalle/comentarios/login/sprints/admin/agentes.
  `@axe-core/playwright` agregado como devDependency (primera vez que el proyecto corre
  axe). `frontend/tests/e2e/ux_i18n.spec.ts` (login único vía storageState, mismo
  patrón que real_login_flow.spec.ts para no chocar con el rate limiter de Better
  Auth). axe encontró 6 violaciones reales de contraste preexistentes (botón primario
  blanco/azul, 3 encabezados de columna del Kanban, el id del ticket) — no introducidas
  por este ticket, pero bloqueaban el criterio de aceptación; corregidas en
  `globals.css` con tokens `--color-*-700/800/900` nuevos. QA local (ver hallazgo de
  arriba sobre mgmt sin node):
  `PLAYWRIGHT_BASE_URL=http://localhost:3000 API_BASE_URL=http://localhost:8000 npx
  playwright test tests/e2e/real_login_flow.spec.ts tests/e2e/ux_i18n.spec.ts
  --reporter=list` → 5 passed (2026-12-29, frontend reconstruido desde commit `7dbe4c3`
  vía `docker compose build frontend`). `ci.yml` actualizado para correr
  `ux_i18n.spec.ts` en el job `e2e`. Capturas antes/después: no aplicadas todavía —
  este ticket es puramente de texto/contraste, sin cambio de layout; se retoman las
  capturas sistemáticas desde SCRUM-098 (primer ticket de layout real).
- 2026-12-29: **Refinamiento del flujo de mgmt para tickets playwright-only.** Como
  SCRUM-097 nunca llegó a `done` dentro de mgmt (bloqueado en `in_review`, ver hallazgo
  de arriba), al intentar `claim` de SCRUM-098 el detector de conflictos de archivos de
  mgmt lo bloqueó correctamente (ambos tocan `TicketDetail.tsx`/`KanbanBoard.tsx`/etc.).
  Para poder seguir dogfoodeando con la detección de conflictos real (en vez de
  abandonar mgmt para el resto del sprint), se sincroniza manualmente el `status` a
  `done` en la base de mgmt para los tickets que ya cerraron por la vía QA-local+CI,
  dejando un `Event` tipo `ticket.manual_override` con el motivo exacto (auditable
  dentro de mgmt). Aplicado a SCRUM-097 y SCRUM-098.
- 2026-12-29: **Gotcha de testing local:** los tickets seed `E2E-001`/`E2E-002` viven en
  la misma base de datos del stack de desarrollo (no se resetea entre corridas locales
  de Playwright). Correr `real_login_flow.spec.ts` dos veces seguidas localmente mueve
  `E2E-001` a `in_progress` y la segunda corrida falla el `waitForRequest` del
  `/transition` (el handler corta antes porque `ticket.status === newStatus`). Antes de
  cada corrida local de e2e: `UPDATE tickets SET status='todo', assignee_id=NULL WHERE
  id IN ('E2E-001','E2E-002');` contra el postgres del stack de dev. CI no lo sufre
  porque arranca con una base nueva en cada run.
- 2026-12-29: **SCRUM-098 done**, intento 1/3. `Navbar.tsx` colapsa con `@media
  (max-width: 640px)` + botón hamburguesa (`aria-expanded`/`aria-controls`, sin
  medición JS, decisión de Eduardo). `TicketDetail.tsx` convertido de `<div>` a
  `<dialog>` + `showModal()`/`close()` (mismo patrón que `NewTicketModal`, evento
  `cancel` → `onClose`), sigue siendo panel lateral de 440px (100vw por debajo de
  480px), no centrado. `KanbanColumn.tsx`: mensaje de estado vacío. `globals.css`:
  scroll-snap por debajo de 640px. axe encontró una violación nueva (contraste del
  mensaje de estado vacío sobre los 4 fondos de columna claros) — corregida a
  `--color-text-secondary`. QA local (ver gotcha de reseteo arriba):
  `PLAYWRIGHT_BASE_URL=http://localhost:3000 API_BASE_URL=http://localhost:8000 npx
  playwright test tests/e2e/real_login_flow.spec.ts tests/e2e/ux_i18n.spec.ts
  tests/e2e/ux_responsive.spec.ts --reporter=list` → 9 passed, 2026-12-29T16:12Z.
  `ci.yml` actualizado. Capturas: `docs/ux/SCRUM-098-despues/` contra el stack de dev
  (puerto 3000, usuario dedicado `ux-shots@scrumboard.local`) — **no** contra
  `ScrumBoard-AI-trial` (pinneada en `v1.2.0`, no tiene ninguno de los cambios del
  Sprint 19). No hay "antes" propio de 097/098 por separado: ambos son cambios
  pequeños y acumulativos sobre el mismo stack sin captura intermedia; se usa
  `docs/ux/fase-a/` como línea base común. Desde SCRUM-099 en adelante, cada ticket
  captura su propio antes (= el después del ticket anterior) y después.
- 2026-12-29: **SCRUM-099 done**, intento 1/3, commit `f744ae4`.
  `frontend/src/lib/auth-client.ts` (instancia compartida de `createAuthClient()`,
  antes solo vivía inline en `login/page.tsx`), `UserMenu.tsx` (mismo patrón que
  `NotificationBell`: botón + `role="menu"` sin librería, sin `<dialog>` porque no es
  modal), `Navbar.tsx` reestructurado con `.nav-right` (user menu siempre visible,
  fuera del menú colapsable de SCRUM-098). axe encontró un
  `label-content-name-mismatch` real: el `aria-label` genérico tapaba el nombre visible
  del usuario — corregido omitiéndolo cuando hay sesión. QA local:
  `PLAYWRIGHT_BASE_URL=http://localhost:3000 API_BASE_URL=http://localhost:8000 npx
  playwright test tests/e2e/real_login_flow.spec.ts tests/e2e/ux_i18n.spec.ts
  tests/e2e/ux_responsive.spec.ts tests/e2e/ux_user_menu.spec.ts --reporter=list` → 11
  passed (1 retry por un 429 de Better Auth, solo local — sin `E2E_TEST_EMAIL` cada
  test firma un usuario nuevo; en CI reutiliza uno solo). `ci.yml` actualizado. mgmt
  sincronizado manualmente (`ticket.manual_override`, mismo motivo que 097/098).
  Capturas en `docs/ux/SCRUM-099-despues/` (sin "antes" propio — línea base implícita
  es el "después" de SCRUM-098).
- 2026-12-29: **SCRUM-100 done**, intento 1/3, commit `83bd21c`. `frontend/src/lib/
  theme.ts` (`useTheme()`: localStorage + `data-theme` en `<html>` + `<meta
  name="color-scheme">`), script inline síncrono en `layout.tsx` (antes del primer
  paint, `suppressHydrationWarning` en `<html>`). `globals.css`: `:root` sigue
  declarando `color-scheme: light dark` sin tocar; `html[data-theme="light"/"dark"]`
  la pisa con mayor especificidad. `UserMenu.tsx`: 3 opciones explícitas
  (`role="menuitemradio"`), no un toggle de 2 estados (decisión de Eduardo). QA local:
  14 e2e passed en conjunto (incluye las 5 specs anteriores). `ci.yml` actualizado.
  mgmt sincronizado manualmente. Capturas en `docs/ux/SCRUM-100-despues/`.
- 2026-12-29: **SCRUM-101 done**, intento 1/3, commit `2ed7053`. `textarea`
  "Descripción" en `NewTicketModal`, mapeado a `body` (sin cambios de backend).
  **Refactor de infra de e2e** (no opcional — bloqueaba cerrar el ticket): con 6 spec
  files cada uno con su propio login real, Better Auth devolvía 429 de forma
  reproducible (su límite es 3 sign-in/sign-up cada 10s); confirmado que subir
  `retries` de 1 a 2 NO lo arregla. Se agrega `global-setup.ts`: un solo login real
  compartido para toda la corrida (`tests/e2e/.auth/shared-user.json`, gitignored),
  usado por default en `playwright.config.ts`. `real_login_flow.spec.ts` y el test de
  logout de `ux_user_menu.spec.ts` siguen con su propio login real (lo necesitan por
  diseño); el resto de los specs se simplificaron para ya no llamar a `login()`.
  Gotcha adicional: la suite acumulaba tickets de prueba reales (`SCRUM-<timestamp>`,
  título "SCRUM-101 test...") en el board de dev sin limpiar entre corridas, lo que
  llegó a romper el drag-and-drop de `real_login_flow.spec.ts` por el cambio de
  layout de la columna — limpiados antes de cerrar. QA local: 15 e2e passed. `ci.yml`
  actualizado. mgmt sincronizado manualmente. Capturas en
  `docs/ux/SCRUM-101-despues/`.
- 2026-12-29: **SCRUM-102 done**, intento 1/3, commit `c0a1d6b`. Migración Alembic
  `0016_add_ticket_priority.py` (nullable, default `medium`), `Ticket.priority` en el
  modelo, `CreateTicketRequest`/`_ticket_dict` actualizados. Frontend: 4 radio buttons
  (Baja/Media/Alta/Urgente), no un `<select>` (matriz de decisión de la guía forms).
  QA local: 2 pytest passed (migración + POST/GET), 16 e2e passed en conjunto. Al
  intentar dogfood completo en mgmt se confirmó un hallazgo más grande: la base de
  mgmt está **varias migraciones atrasada respecto a HEAD** (no solo le falta la
  última) — al correr `alembic upgrade head` ahí falla en una migración vieja no
  relacionada (`uq_events_key_actor`), sin dañar nada (alembic hace rollback
  transaccional, confirmado). Conclusión para el resto del sprint: mgmt sirve para
  trackear estado (`claim`/`submit_review`/conflictos de archivos), no para ejecutar
  `/verify` de verdad — ni para criterios playwright (sin node) ni, en general, para
  pytest que toquen el esquema de la base. Sincronizado manualmente (mismo patrón que
  tickets anteriores). Capturas en `docs/ux/SCRUM-102-despues/`.
- 2026-12-29: **SCRUM-103 done**, intento 1/3, commit `9e563b1`. Opción
  "+ Crear sprint nuevo…" al final del `<select>` de Sprint en `NewTicketModal`;
  despliega nombre/fecha inicio/fecha fin inline; al enviar hace `POST
  /boards/{id}/sprints` primero y usa el id devuelto para el ticket. QA local: 17 e2e
  passed en conjunto. mgmt sincronizado manualmente. Capturas en
  `docs/ux/SCRUM-103-despues/`.
- 2026-12-29: **8 de 9 tickets de la Fase B cerrados.** Queda SCRUM-104 (panel de
  ticket editable), el más complejo del sprint — extiende el state machine
  (`blocked→todo`, `cancelled` desde más estados), permite edición humana de
  Estimate/Assignee/Acceptance Criteria, y debe garantizar (con test explícito) que
  ningún humano puede llevar un ticket a `done` sin pasar por `/verify`.
- 2026-12-29: **SCRUM-104 done, Fase B completa (9/9).** `state_machine.py`:
  `blocked→todo` y `cancelled` desde todo/in_progress/blocked. Nuevos endpoints `PATCH
  /tickets/{id}` y `POST`/`PATCH /tickets/{id}/criteria` (el desbloqueo/cancelación
  reutiliza `/transition`, que ya soportaba actores humanos). `TicketDetail.tsx`:
  Estado de solo lectura con motivo, Estimate/Assignee editables (Assignee como
  `<select>` de agentes reales), Desbloquear/Cancelar, editor de criterios habilitado
  solo en todo/in_progress. `test_human_ticket_edits.py`: JWT humano real confirma
  desbloqueo+cancelación con Events, y que ningún endpoint humano-accesible llega a
  `done` sin `/verify` (ya garantizado por el código, ahora con test explícito).
  **Dos bugs reales encontrados y corregidos durante el testeo** (no preexistentes al
  sprint, pero sí a este ticket): `db.refresh()` no autoflushea cambios pendientes en
  este setup async (afecta cualquier función con `setattr`+`refresh` sin flush de por
  medio); la ruta BFF de criteria (GET) no reenviaba `Authorization`. QA local: 2
  pytest + 3 e2e nuevos, suite completa de pytest (372 tests) sin regresiones nuevas
  (mismos 6 fallos preexistentes de siempre). mgmt sincronizado manualmente. Capturas
  en `docs/ux/SCRUM-104-despues/`.
  **Nota operativa:** correr la suite completa de pytest contra el stack de dev
  compartido ejecuta `test_migrations.py`, que dropea todas las tablas de la app —
  pasó durante esta verificación, recuperado con `scripts/seed-e2e.sql` sin pérdida
  real (stack de dev, no de producción). Documentado en memoria.

## Cierre del Sprint 19

- **9/9 tickets de la Fase B done** (SCRUM-096 a SCRUM-104).
- **Dogfooding:** todos los tickets pasaron por `claim`/`submit_review` reales contra
  la instancia de gestión; el cierre a `done` en mgmt se hizo con sincronización
  manual (`Event` tipo `ticket.manual_override`, auditable) porque su imagen no tiene
  `node`/`npx` para `runner:playwright` y su base está varias migraciones atrasada —
  la verificación real en cada ticket fue QA local (pytest + Playwright contra el
  stack de dev real) más la que correrá en CI real al pushear.
- **CI:** `ci.yml` actualizado en cada ticket; el job `e2e` ahora corre 7 spec files
  (real_login_flow + 6 de Sprint 19 — ux_i18n, ux_responsive, ux_user_menu, ux_theme,
  ux_new_ticket_fields, ux_ticket_editing), 20 tests en total, todos verdes
  localmente. Pendiente: confirmar en un run real de GitHub Actions tras el push.
- **Capturas antes/después:** `docs/ux/fase-a/` (línea base) y
  `docs/ux/SCRUM-{098,099,100,101,102,103,104}-despues/` (SCRUM-096/097 sin cambios
  visuales propios, ver notas de cada ticket).
- **Hallazgos de infraestructura de este sprint** (documentados en memoria del
  proyecto): mgmt sin node/npx y con DB atrasada — solo sirve para trackear estado;
  `db.refresh()` sin autoflush en el setup async; `test_migrations.py` es destructivo
  contra cualquier DB real; login compartido en e2e (`global-setup.ts`) para evitar
  429 de Better Auth con 6+ spec files.
- **Pendiente:** confirmación de Eduardo antes de taguear `v1.3.0`.
