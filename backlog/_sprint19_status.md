# Sprint 19 — Mejora UX/UI (dogfooding, mismas reglas de siempre)

**Estado:** in-progress — Fase A aprobada (con ajustes), Fase B en curso.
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

1. **SCRUM-096** — Corregir README (`docs/HALLAZGOS_PRUEBA.md`)
2. **SCRUM-097** — i18n es/en, `lang="es"` (toca todas las pantallas)
3. **SCRUM-098** — Responsive: navbar breakpoint CSS, detalle como `<dialog>`, scroll-snap, estados vacíos
4. **SCRUM-099** — Cerrar sesión (menú de usuario)
5. **SCRUM-100** — Tema Claro/Oscuro/Sistema (en el menú de usuario de 099)
6. **SCRUM-101** — Campo Descripción al crear ticket
7. **SCRUM-102** — Prioridad al crear ticket (+ migración `priority`)
8. **SCRUM-103** — Crear sprint inline desde el modal de ticket nuevo
9. **SCRUM-104** — Panel de ticket editable (Estimate/Assignee, desbloquear, cancelar, criterios solo en todo/in_progress)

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
