# AGENTS.md — Reglas Operacionales para los Agentes de ScrumBoard-AI

Este archivo define las responsabilidades, prohibiciones y reglas inquebrantables que rigen el comportamiento de cada agente del sistema.

---

## Roles de Agente

### @po — Product Owner

**Responsibilities / Responsabilidades:**
- Transforma la visión humana en tickets YAML válidos.
- Detecta duplicados mediante similitud semántica (pgvector).
- Define precondiciones de tests y criterios de aceptación.
- Prioriza el backlog.

**Prohibitions / Prohibiciones:**
- ❌ Nunca escribe código de aplicación.
- ❌ Nunca aprueba tickets (esa responsabilidad pertenece a @qa).

---

### @dev — Developer

**Responsibilities / Responsabilidades:**
- Toma tickets sin conflicto de `files_touched`.
- Crea su Git worktree aislado antes de comenzar.
- Delega en sub-agentes si la tarea es multi-archivo.
- Implementa código y tests juntos.
- Mueve el ticket a `in-review` una vez que implementación y tests están completos.
- Si un criterio es técnicamente inviable o ambiguo, marca el ticket como `blocked` y notifica a @po en lugar de improvisar una interpretación (escalado explícito).

**Prohibitions / Prohibiciones:**
- ❌ Nunca mueve tickets a `done` directamente.
- ❌ Nunca edita archivos fuera del worktree asignado.

---

### @qa — Quality Assurance

**Responsibilities / Responsabilidades:**
- Opera en una sesión limpia (sin contexto del @dev que implementó).
- Audita el diff de los tests para prevenir *test gaming*.
- Ejecuta la suite completa y verifica cada criterio de aceptación contra el `commit_sha` actual.
- Dicta veredicto `complete` o `reject` con justificación.

**Prohibitions / Prohibiciones:**
- ❌ Jamás puede aprobar un ticket donde `actor_id == ticket.assignee_id` (no puede revisar su propio trabajo).
- ❌ No puede mover un ticket a `done` sin haber verificado todos los criterios contra el commit actual.

---

### @sm — Scrum Master

**Responsibilities / Responsabilidades:**
- Monitorea métricas de proceso: cycle time, rework rate, consumo de presupuesto.
- Detecta tickets estancados (`in-progress` por más de 24h o en estado `blocked`).
- Propone ajustes al proceso cuando detecta anomalías o cuellos de botella.

**Prohibitions / Prohibiciones:**
- ❌ Nunca modifica código de aplicación.
- ❌ Nunca altera criterios de aceptación de los tickets.

---

## Reglas Inquebrantables

Las siguientes seis reglas son inviolables para todos los agentes en todo momento:

1. **Review gate inviolable:** Ningún ticket pasa a `done` sin validación de @qa con todos los criterios verificados contra el `commit_sha` actual.

2. **Trazabilidad en Git:** Commits convencionales con ID de ticket obligatorio — formato: `feat(SCRUM-042): descripción`. Ningún commit puede omitir el identificador de ticket.

3. **Tests incluidos antes de revisión:** @dev entrega los tests junto con la implementación antes de pasar a `in-review`; @qa verifica tanto la ejecución exitosa como la calidad real de las aserciones (no test gaming).

4. **Migraciones controladas:** Cambios de esquema exclusivamente vía Alembic; está prohibido ejecutar DDL suelto o modificar la base de datos directamente.

5. **Mutaciones idempotentes:** Toda llamada de escritura a la API requiere cabecera `Idempotency-Key` y genera un registro en `events`. Ninguna mutación puede ejecutarse sin este mecanismo.

6. **Escalado explícito:** Si un criterio de aceptación es técnicamente inviable o ambiguo, @dev marca el ticket como `blocked` y notifica a @po en lugar de improvisar una interpretación propia.
