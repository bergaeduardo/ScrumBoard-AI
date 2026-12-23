# Pendientes de producto — ScrumBoard-AI

Ideas registradas por el humano, todavía **no priorizadas**. No son tickets: cuando se decida el Sprint 19, @po las convierte en YAML con criterios de aceptación. Hasta entonces, ningún agente trabaja sobre ellas.

## P-001 · Feed de actividad del agente en vivo
- **Registrado:** 2026-11-26
- **Destino sugerido:** Sprint 19 (después de v1.2)
- **Problema:** el tablero muestra el estado de cada ticket, pero no qué está haciendo el agente en ese momento (archivos que edita, tests que corre, costo acumulado).
- **Propuesta:** evento ligero `agent.progress` publicado por el agente vía la API (con `Idempotency-Key`, escrito en `events`) y una tool MCP para publicarlo. La UI lo muestra como feed en el detalle del ticket y como indicador "trabajando ahora" en la tarjeta.
- **Depende de:** SCRUM-092 (MCP funcional). La parte de UI depende de SCRUM-089 (login humano).

## P-002 · Vista animada de agentes (estilo videojuego)
- **Registrado:** 2026-11-26
- **Opción 1 (fuera del producto, sin código):** `pixel-office-openclaw` (MIT) corriendo en local junto a OpenClaw, versión fijada, solo en 127.0.0.1 y con `--no-chat` para no inyectar mensajes en las sesiones de @dev/@qa. No forma parte del repo ni del backlog.
- **Opción 2 (Sprint 19 o posterior):** vista "Oficina" en la UI de Next.js (PixiJS o Phaser) animada por el stream de `events` del tablero (`claim` → escritorio, `submit_review` → camina hacia @qa, `reject` → cara triste, `blocked` → signo de exclamación); se enriquece con P-001.
- **Depende de:** SCRUM-089 (login humano) y, para animaciones finas, P-001.
- **A revisar:** licencias de sprites antes de incluir assets en un producto open-source.
