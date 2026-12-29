# Propuesta UX/UI — Sprint 19, Fase A (2026-12-29)

**Estado: propuesta, sin implementar.** Insumos: tus notas de prueba sobre v1.2.0,
`docs/HALLAZGOS_PRUEBA.md`, capturas reales con Playwright (375px y 1280px) de login,
board, detalle de ticket, nuevo ticket, sprints, admin y agentes — en
`docs/ux/fase-a/{desktop,mobile}-0N-*.png` — e inspección directa del código
(`frontend/src/`). Consulté `modern-web-guidance` (dark-mode-toggle, dialog,
responsive-design, forms, navbar, color, accessibility, form-factor-adaptation) para que
cada propuesta siga un patrón estándar probado, no una solución inventada.

Los problemas van en el orden en que los reportaste. Después agrego 2 que encontré yo
mismo revisando el código, relacionados con lo mismo.

---

## 1. Falta cerrar sesión

**Evidencia:** `frontend/src/app/Navbar.tsx` solo tiene los links Board/Sprints/Agents/Admin.
`signOut` existe en `src/lib/auth.ts` pero no se usa en ningún componente — no hay botón
en ningún lado.

**Propuesta:** agregar un menú de usuario a la derecha del navbar (nombre del humano
logueado + ícono), que abre un `popover` con una sola opción, "Cerrar sesión". Al
elegirla: `authClient.signOut()` y después `window.location.href = "/login"` (navegación
dura, no `router.push` — el mismo motivo por el que `router.push` rompía el login en
SCRUM-089: una soft-navigation puede servir una página cacheada que todavía cree que hay
sesión).

## 2. Modo oscuro activable/desactivable

**Evidencia:** `globals.css` ya declara `color-scheme: light dark` en `:root` y sigue el
sistema operativo — pero no hay ningún control para fijarlo manualmente.

**Propuesta, siguiendo la guía `dark-mode-toggle`:** la guía es explícita en que la
mayoría de los sitios **no** necesitan un toggle permanente en la barra superior — eso es
más un patrón de sitios para desarrolladores. Como vos lo pediste igual, lo correcto por
la guía es ponerlo en una superficie de configuración aparte, no en el header: un ítem
"Apariencia" dentro del mismo menú de usuario del punto 1, con un control de 2 estados
(Sistema / lo opuesto a lo que se ve ahora — así es como la guía recomienda modelarlo,
para que alternar no "fije" el tema sin querer cuando coincide con el del sistema). Se
guarda en `localStorage` y se refleja actualizando el `<meta name="color-scheme">`, sin
tocar el CSS existente.

## 3. No es responsiva en pantallas chicas

**Evidencia (capturas):** `mobile-01-login.png` — el navbar desborda, "ScrumBoard-AI" pasa
a 2 líneas y se superpone con "Admin". `mobile-02-board.png` — las 5 columnas del Kanban
siguen en fila horizontal, hay que scrollear para ver "in review"/"blocked"/"done", sin
ninguna señal de que existen. `mobile-03-ticket-detail.png` — el panel de detalle es un
`<div>` de **440px fijos** (`TicketDetail.tsx` línea 35) sobre una pantalla de 375px: el
texto se corta literalmente ("TANCE CRITERIA" en vez de "ACCEPTANCE CRITERIA"). En
`desktop-03-ticket-detail.png` (1280px) el mismo panel fijo tapa las columnas "blocked" y
"done" del board — el problema no es solo de celular, es que el panel nunca se adapta al
espacio disponible.

**Propuesta:**
- **Navbar:** patrón de la guía `navbar` — un único `<nav>`, con botón hamburguesa +
  `popover` cuando no entra todo en la fila, e inline cuando sí entra. Sin breakpoint fijo:
  se mide si la fila entra y se decide con JS, así que agregar un link no vuelve a romper
  esto.
- **Panel de detalle → `<dialog>` real:** en vez de un `div` de ancho fijo, usar un
  `<dialog>` nativo (guía `dialog`, Regla 1: interrumpe y bloquea la página, que es
  justo el caso). Esto resuelve el desborde (el `<dialog>` se dimensiona con CSS normal,
  `width: min(440px, 100vw - 2rem)`) **y** de regalo arregla 3 problemas de accesibilidad
  que el `div` actual no tiene: `Esc` para cerrar, foco atrapado dentro del panel, y que un
  lector de pantalla lo anuncie como diálogo. Hoy ninguna de las 3 funciona.
- **Columnas del Kanban en móvil:** scroll horizontal con `scroll-snap` por columna (una
  pantalla completa por columna) + un selector de columna (pestañas o puntos) arriba, para
  que se sepa que hay más sin tener que adivinar.
- **Tablas de Admin/Agentes:** ya son angostas y van a entrar bien a 375px tal cual están;
  si crecen en columnas a futuro, usar el patrón de la guía `responsive-table`.

## 4. No se puede crear un sprint nuevo al crear un ticket

**Evidencia:** `KanbanBoard.tsx` → `NewTicketModal`, el `<select>` de Sprint (línea 113)
solo lista sprints que ya existen (`sprints.map(...)`). Crear uno nuevo obliga a cancelar,
ir a `/sprints`, crear ahí, volver, y recién entonces aparece en la lista.

**Propuesta:** agregar una última opción en ese mismo `<select>`, `"+ Crear sprint
nuevo…"`. Al elegirla, se despliega un mini-formulario inline (nombre, fecha inicio, fecha
fin) **dentro del mismo diálogo**; al enviar el ticket, primero se crea el sprint
(`POST /boards/{id}/sprints`, ya existe) y se usa su `id` — una sola acción, sin salir del
modal.

## 5. No se puede indicar prioridad al crear un ticket

**Evidencia:** `NewTicketModal` solo tiene Title/Type/Sprint/Estimate. No hay campo de
prioridad en el formulario ni se envía en el `payload`.

**Propuesta:** agregar un campo "Prioridad" con 4 opciones (Baja/Media/Alta/Urgente). Por
la matriz de decisión de la guía `forms` (2–5 opciones excluyentes → radio buttons, no
`<select>`, para que se vean todas de un vistazo), usar radio buttons en vez de un
dropdown. **A confirmar antes de hacer el ticket de Fase B:** hay que revisar si el modelo
de `Ticket` en la API ya tiene una columna `priority` persistente o si hace falta una
migración — lo marco como pregunta abierta, no asumí la respuesta.

## 6. No se puede describir qué se necesita al crear un ticket

**Evidencia:** el modelo `CreateTicketPayload` (`api-client.ts`) y el backend
(`CreateTicketRequest` en `api/app/http/routes/tickets.py`) **ya tienen** un campo `body`
opcional — el formulario simplemente nunca lo expone.

**Propuesta:** agregar un `<textarea>` "Descripción" al modal, mapeado directo a `body`.
Es el ítem de menor esfuerzo de toda la lista: no hace falta tocar el backend.

## 7. El detalle del ticket debe estar en español

**Evidencia:** `TicketDetail.tsx` tiene "Status/Assignee/Estimate/Acceptance
Criteria/Event Timeline/Comments" fijos en inglés, y muestra el valor crudo del backend
(`todo`, `in_progress`...) tal cual, sin traducir. Lo mismo pasa en las columnas del
Kanban ("TODO/IN PROGRESS/IN REVIEW/BLOCKED/DONE" en `KanbanColumn.tsx`) y en
Sprints/Admin/Agentes — no es solo el popup, es toda la interfaz.

**Propuesta:** un diccionario único de strings en español (archivo chico, sin librería de
i18n completa — la superficie de la app no lo justifica todavía) con las etiquetas fijas y
un mapeo de los valores de estado (`todo` → "Por hacer", `in_progress` → "En progreso",
`in_review` → "En revisión", `blocked` → "Bloqueado", `done` → "Hecho"), usado en Kanban +
detalle + formularios + las otras pantallas. De paso, `<html lang="en">` en `layout.tsx`
pasa a `lang="es"` — la guía de accesibilidad lo pide para que lectores de pantalla y
traductores del dispositivo elijan el idioma correcto.

## 8. No hay forma de modificar Status, Assignee, Estimate, Acceptance Criteria

**Evidencia:** `TicketDetail.tsx` es 100% de solo lectura — `<dd>{ticket.status}</dd>` es
texto plano, sin ningún input. La única forma de cambiar esto hoy es la API/MCP
directamente; ni `/admin` ni `/agents` tocan tickets.

**Esto es una decisión de producto, no solo de UI, y te la dejo planteada en vez de
asumirla:** el README dice textualmente que el rol humano es "visión de producto y
decisiones de desbloqueo" — las transiciones de estado (`claim`/`submit_review`/`verify`/
`complete`) las hace el motor de reglas (review gate: actor ≠ assignee, criterios
ejecutados de verdad) y están pensadas para agentes, no para que un humano las puentee a
mano. Si un humano pudiera poner cualquier ticket en `done` desde la UI sin pasar por
`/verify`, se rompe exactamente la garantía central del producto (que ya costó 3 sprints
de rework afianzar).

Propongo un término medio:
- **Editable por humano:** `Estimate`, `Assignee` (reasignar para desbloquear), y
  `Acceptance Criteria` (agregar/editar criterios **antes** de que el ticket entre en
  revisión — después de `in_review` debería quedar congelado, para no mover el objetivo
  a mitad de partido).
- **Solo lectura, con motivo visible:** `Status` — en vez de nada, mostrar **por qué**
  está en ese estado y qué acción de agente lo movería (ej. "En revisión — esperando que
  @qa verifique"), para que no parezca un bug sino una regla.

Decime si preferís esto, o si realmente querés que el humano pueda forzar transiciones de
estado directamente (en ese caso habría que decidir si eso pasa por las mismas reglas del
review gate o las esquiva, con los riesgos que ya conocemos).

## 9. No se pueden adjuntar archivos ni capturas

**Evidencia:** `CommentBox.tsx` es un `<textarea>` + botón "Post", nada de `<input
type="file">`. No hay tabla de adjuntos en el modelo de datos tampoco.

**Propuesta:** esta es la de mayor alcance de las 9 — necesita backend (tabla
`attachments`: ticket_id, filename, mime, size, uploaded_by, storage_path/url; endpoint de
subida; almacenamiento en un volumen montado para empezar, no S3 todavía) además de UI.
La dejo marcada para que en Fase B sea su propio ticket (o 2), no una línea más de otro.

---

## Hallazgos propios (revisando el código para lo de arriba)

- **El panel de detalle usa colores y espaciados a mano** (`#64748b`, `#94a3b8`, `16px`...)
  en vez de los tokens que ya existen en `globals.css` (`--color-slate-600`,
  `--spacing-4`...) y que sí usa `NewTicketModal`. Es inconsistencia pura, no una decisión:
  arreglarlo de paso al convertir el panel en `<dialog>` (punto 3).
- **El estado vacío de una columna del Kanban es directamente nada** (espacio en blanco).
  Agregar un texto chico tipo "Sin tickets en este estado" por columna — barato y mejora
  la primera impresión del tablero recién creado.

---

## Dirección visual general

El sistema de tokens de `globals.css` (paleta OKLCH azul/slate/verde, escala de espaciado
`--spacing-1` a `--spacing-8`, familia `Geist/Inter`) está bien pensado — el problema no es
que falte, es que no se usa en todos lados (ver hallazgo de arriba). Propuesta: reforzarlo,
no reemplazarlo.

- **Tipografía:** hoy los tamaños de fuente son literales y dispersos (11px, 11.5px, 13px,
  13.5px, 15px, 20px...). Definir una escala chica de 5 pasos (`--font-xs` a
  `--font-xl`) con `clamp()` para que el texto escale un poco con el viewport sin salirse
  de rango (siguiendo la guía `responsive-design`: mínimo y máximo en unidades relativas a
  la fuente, nunca solo `vw`, para no romper el zoom del navegador).
- **Color:** mantener la paleta OKLCH actual; verificar contraste 4.5:1 en texto normal y
  3:1 en bordes de inputs/estados (guía `color`) — esto se comprueba solo con las pruebas
  de axe que vas a pedir en Fase B, no hace falta rehacer la paleta a mano.
- **Espaciado:** usar siempre `--spacing-N` existente; ninguna regla nueva debería escribir
  un número de píxeles de margin/padding suelto.
- **Estados vacíos:** mensaje corto + tono neutro ("Sin tickets en este estado", "Sin
  sprints todavía", "Sin agentes registrados") en vez de espacio en blanco silencioso.
- **Estados de carga:** reemplazar el texto "Loading…" por un esqueleto con la misma forma
  del contenido final (barras grises del alto aproximado de título/campos), respetando
  `@media (prefers-reduced-motion: reduce)` que ya existe en `globals.css` — sin animación
  de shimmer si el usuario la desactivó.

---

## Modern Web Guidance

Consulté `modern-web-guidance` (`dark-mode-toggle`, `dialog`, `responsive-design`,
`forms`, `navbar`, `color`, `accessibility`, `form-factor-adaptation`) para anclar cada
propuesta de arriba a un patrón documentado en vez de inventar uno: el toggle de tema como
control de 2 estados en una superficie aparte (no en el header), el panel de detalle como
`<dialog>` nativo en vez de un overlay hecho a mano, el navbar con colapso medido por JS en
vez de un breakpoint fijo, y radio buttons (no `<select>`) para la prioridad por tratarse
de 2–5 opciones excluyentes. En Fase B se vuelve a consultar antes de escribir cada
componente, como pide la skill.

---

## Qué sigue

Esto es una propuesta — **no implementé nada todavía**. Si la apruebas (con o sin
cambios), en Fase B @po la convierte en tickets de 1 a 4 criterios verificables cada uno
(tests de comportamiento con Playwright, accesibilidad con axe sin violaciones serias,
sin desbordes a 375px y 1280px), con el primero siendo la corrección del README según
`docs/HALLAZGOS_PRUEBA.md`, dogfooding contra la instancia de gestión con las mismas
reglas de siempre.
