# Hallazgos de la prueba v1.2.0 como usuario humano (2026-12-28)

Instancia de prueba levantada desde el tag `v1.2.0` en un clon aparte
(`ScrumBoard-AI-trial`), separada del checkout de desarrollo y de la instancia de
gestión. Este archivo registra, paso a paso, dónde el README no funcionó tal cual está
escrito: el comando documentado, el error real, y qué hice en su lugar. **No se corrigió
el README** — eso queda para después, a propósito.

## 1. `docker compose up` con puertos distintos vía override no funciona como se espera

**README no lo cubre**, pero es el primer obstáculo al intentar correr una segunda
instancia en la misma máquina sin tocar la que ya corre.

Probé el patrón estándar de Docker Compose: un `docker-compose.override.yml` con
`ports:` nuevos para cada servicio. Resultado: Compose **concatena** la lista `ports:`
del archivo base con la del override en vez de reemplazarla — terminé con cada servicio
intentando publicar *ambos* puertos (el original 3000/8000/etc. y el nuevo), y el
original chocó contra la instancia de desarrollo que ya lo tenía ocupado:

```
Bind for 0.0.0.0:3000 failed: port is already allocated
```

**Lo que hice en su lugar:** edité los puertos directamente en el `docker-compose.yml`
de este clon (es descartable, no el repo real) en vez de usar un override.

## 2. Falta `.gitattributes` — un clon en Windows rompe `api/entrypoint.sh`

**README no lo menciona.** Al clonar en Windows, `api/entrypoint.sh` quedó con
terminadores CRLF (git no normaliza a LF sin un `.gitattributes` que lo fuerce). El
container `api` no arrancaba:

```
exec ./entrypoint.sh: no such file or directory
```

**Lo que hice en su lugar:** `sed -i 's/\r$//' api/entrypoint.sh` antes de construir la
imagen. Confirmé que **no existe `.gitattributes`** en el repo — este problema se repite
en cualquier clon fresco desde Windows (ya había pasado antes con la instancia de
gestión, documentado en sprints anteriores).

## 3. La migración alternativa de Better Auth que sugiere el README está incompleta

README, sección "Better Auth database migration", ofrece 2 caminos:
```bash
DATABASE_URL=... bash frontend/scripts/migrate-better-auth.sh   # usa @better-auth/cli migrate
# o
psql "$DATABASE_URL" -f frontend/drizzle/0001_better_auth_jwks.sql
```

Comparé `frontend/drizzle/0001_better_auth_jwks.sql` contra `scripts/migrate-better-auth.sql`
(el que de verdad se usa en Sprint 17/18 y en CI): el de `drizzle/` **solo crea la tabla
`jwks`**, le faltan `user`, `session`, `account` y `verification` — sin esas tablas no
hay login humano posible. Además nombra las columnas en `snake_case`
(`public_key`, `created_at`) en vez del `camelCase` entre comillas que espera el código
(`"publicKey"`, `"createdAt"`).

**Lo que hice en su lugar:** apliqué `scripts/migrate-better-auth.sql` directo (el que sí
crea las 5 tablas con los nombres correctos). No probé la ruta de `@better-auth/cli
migrate` (`migrate-better-auth.sh`) — puede que funcione, pero requeriría instalar
dependencias de `frontend/` solo para correr el CLI.

## 4. README no explica cómo crear el primer agente admin (bootstrap eliminado)

**El comando documentado no funciona.** README, "Connecting an AI Agent via API Token":

```bash
curl -X POST http://localhost:8000/agents \
  -H "Content-Type: application/json" \
  -d '{"name": "@dev-alpha", "role_scrum": "dev"}'
```

Lo reproduje tal cual contra la instancia nueva:

```
{"detail":"Missing or invalid Authorization header"}
HTTP 401
```

Este comando asume el modo *bootstrap* (crear el primer agente sin autenticación), que
se eliminó de raíz en el Sprint 15.1 (`SCRUM-070`, ver `README` → "Problemas conocidos" y
`backlog/`). `POST /agents` **siempre** exige `Authorization: Bearer <token-admin>` ahora
— no hay excepción para el primer agente. El README nunca quedó actualizado tras ese
cambio y no menciona en ningún lado cómo conseguir ese primer token admin.

Además, el body de ejemplo del README **también** fallaría aparte por un segundo motivo:
falta el campo `max_budget_usd` (requerido, sin default) — no documentado tampoco.

**Lo que hice en su lugar:** usé `api/scripts/create_admin.py` (existe en el repo,
**no está mencionado en el README en absoluto**):

```bash
DB_URL=postgresql+asyncpg://... python api/scripts/create_admin.py --name @admin --role admin
```

Con el token que imprime, recién ahí `POST /agents` funciona (agregando
`max_budget_usd`).

## 5. Acceder por `127.0.0.1` en vez de `localhost` rompe el login (no es bug, pero no está advertido)

Con `BETTER_AUTH_URL`/`BETTER_AUTH_TRUSTED_ORIGINS` configurados en `http://localhost:3001`,
abrir el navegador en `http://127.0.0.1:3001/login` y loguearse da **"Invalid origin"** —
Better Auth valida el origen de forma estricta y no trata `127.0.0.1` y `localhost` como
equivalentes, aunque apunten a la misma máquina. El README no menciona esto en ningún
lado (ni en Quick Start ni en Production Deployment).

**Lo que hice en su lugar:** usar `http://localhost:3001` (coincidiendo exactamente con
lo configurado) en vez de `127.0.0.1`.

## Resumen para una futura corrección del README (no aplicada todavía)

| # | Sección afectada | Qué falta corregir |
|---|---|---|
| 1 | (ninguna, falta agregar) | Advertir que un 2do `docker compose up` en la misma máquina necesita puertos propios editados directo en el yml, no un override de `ports:` |
| 2 | (ninguna, falta agregar) | Agregar `.gitattributes` forzando LF en `*.sh` |
| 3 | "Better Auth database migration" | Sacar o arreglar la alternativa `frontend/drizzle/0001_better_auth_jwks.sql`, o apuntar a `scripts/migrate-better-auth.sql` |
| 4 | "Connecting an AI Agent via API Token" | Documentar `api/scripts/create_admin.py` como paso 0 obligatorio, agregar `Authorization` + `max_budget_usd` al ejemplo de `curl` |
| 5 | (ninguna, falta agregar) | Nota sobre usar el mismo host (`localhost` vs `127.0.0.1`) que `BETTER_AUTH_URL`/`TRUSTED_ORIGINS` |
