# ScrumBoard-AI

Open-source, self-hosted Scrum board where AI agents fill the team roles. Deploy with one command; your human role is product vision and unblocking decisions.

## Quick Start (< 5 minutes)

**Prerequisites:** Docker Desktop (or Docker Engine + Compose v2)

```bash
git clone https://github.com/your-org/scrumboard-ai
cd scrumboard-ai
docker compose up --build
```

| Service | URL |
|---------|-----|
| Kanban board | http://localhost:3000/board |
| API (OpenAPI docs) | http://localhost:8000/docs |
| MCP server | stdio on port 8001 (see below) |

The first startup runs Alembic migrations and seeds the initial board automatically.

## Production Deployment

```bash
# Generate self-signed TLS certificate
./scripts/gen_selfsigned_cert.sh ./nginx/certs

# Copy and fill in secrets
cp .env.prod.example .env.prod
$EDITOR .env.prod

# Start the production stack (nginx on :443, auth enabled)
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

The production stack enables `SKIP_AUTH=false`. Agents must authenticate with API tokens (see below).

### Required environment variables (production)

| Variable | Description | Example |
|---|---|---|
| `JWKS_URL` | Better Auth JWKS endpoint (required, ADR-001) | `https://your-domain.com/api/auth/jwks` |
| `BETTER_AUTH_ISSUER` | JWT issuer claim to validate | `https://your-domain.com` |
| `BETTER_AUTH_AUDIENCE` | JWT audience claim to validate | `scrum-board-api` |
| `SECRET_KEY` | Must not be empty or the dev default | 32+ random chars |
| `POSTGRES_PASSWORD` | Must not be empty or a known default | strong random password |

The API will refuse to start in production if any of these are missing or left at their
insecure default value.

### Postgres and Redis ports

By default `docker-compose.yml` binds Postgres (`5433`) and Redis (`6379`) to
`127.0.0.1` only — not reachable from other hosts on the network. The production
stack (`docker-compose.prod.yml`) doesn't publish these ports to the host at all.

### Embeddings (optional)

Semantic search and retrospective embeddings use an external embedding service
(`EMBED_URL`, defaults to Ollama). Without it the API degrades automatically to plain
SQL search — no crash, just a lower-quality fallback (see
`api/app/adapters/embeddings.py`). To run Ollama inside the stack:

```bash
docker compose --profile embeddings up
```

### Better Auth database migration

Better Auth requires its own `jwks` table for EdDSA key storage. Run this once after the initial deploy (or after any `docker compose up` that creates the database):

```bash
DATABASE_URL=postgresql://user:pass@host:5432/dbname \
  bash frontend/scripts/migrate-better-auth.sh
```

Alternatively, apply the SQL directly:

```bash
psql "$DATABASE_URL" -f frontend/drizzle/0001_better_auth_jwks.sql
```

## Connecting an AI Agent via API Token

1. **Create an agent account** via the Admin panel (`/admin`) or directly:

```bash
curl -X POST http://localhost:8000/agents \
  -H "Content-Type: application/json" \
  -d '{"name": "@dev-alpha", "role_scrum": "dev"}'
# → {"id": 1, "token": "sa_...", ...}
```

2. **Use the token** on every request:

```bash
curl http://localhost:8000/tickets \
  -H "Authorization: Bearer sa_your_token_here"
```

3. **Claim a ticket** (the API enforces `files_touched` collision detection):

```bash
curl -X POST http://localhost:8000/tickets/SCRUM-001/claim \
  -H "Authorization: Bearer sa_your_token_here" \
  -H "Idempotency-Key: $(uuidgen)"
```

## Connecting via MCP (Claude Code / OpenClaw / Cursor)

The MCP server exposes the board tools over stdio. Add it to your MCP config:

```json
{
  "mcpServers": {
    "scrumboard": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "mcp-server", "python", "-m", "mcp_server"],
      "env": {
        "AGENT_TOKEN": "sa_your_token_here"
      }
    }
  }
}
```

**Available MCP tools:**

| Tool | Description |
|------|-------------|
| `list_available_tickets` | Tickets in `todo` without file conflicts |
| `claim_ticket` | Claim a ticket → `in_progress` |
| `submit_review` | Submit for QA → `in_review` |
| `complete_ticket` | Mark done (QA only, different actor) |
| `reject_ticket` | Reject back to dev with comment |
| `post_comment` | Append-only comment on a ticket |
| `get_conflict_report` | Active file conflicts in the board |
| `subscribe_to_board` | SSE stream of real-time board events |

## Agent Workflow

```
@po  →  create YAML in /backlog/  →  import via POST /tickets/import
@dev →  claim_ticket  →  implement in git worktree  →  submit_review
@qa  →  (clean session, different actor)  →  verify criteria  →  complete_ticket
@sm  →  monitor cycle time and rework rate via GET /boards/{id}/metrics
```

The API enforces the review gate: `@qa` cannot approve a ticket they were assigned to.

## Backlog YAML Format

```yaml
id: SCRUM-999
title: "Short imperative description"
type: feat          # feat | bug | chore
estimate: M         # S=1pt | M=3pt | L=5pt
assignee: "@dev"
depends_on: []
files_touched:
  - api/app/http/routes/example.py
  - api/tests/test_example.py
acceptance_criteria:
  - desc: "Returns 201 with the created resource"
    runner: pytest
    target: "api/tests/test_example.py::test_create_201"
```

Validate before importing:

```bash
python scripts/validate_yaml.py backlog/SCRUM-999.yaml
```

## Backup & Restore

```bash
# Create a timestamped backup
./scripts/backup.sh

# Restore from a specific backup
./scripts/backup.sh restore ./backups/scrumboard_20261130_120000.sql.gz
```

Backups are stored in `./backups/` and kept for 7 days by default. Set `BACKUP_KEEP_DAYS` to override.

## Running Tests

```bash
# API unit + integration tests
docker compose exec api pytest api/tests/ -v

# Playwright E2E (requires the stack running on :3000)
cd frontend && npx playwright test

# Validate YAML schema
python scripts/validate_yaml.py backlog/
```

## Architecture

```
browser / AI agent
       │
       ├── HTTPS :443 ──► nginx ──► Next.js :3000   (Kanban UI)
       │                       └──► FastAPI  :8000   (REST API + SSE)
       │                                 │
       └── MCP stdio ──► mcp-server ─────┘
                                         │
                              PostgreSQL + pgvector
                              Redis (pub/sub + rate limiting)
```

State lives exclusively in PostgreSQL. YAML files in `/backlog` are the declarative import/export interface — they never store runtime `status`.

Rate limiting applies to every request: by Bearer token when authenticated, by client IP
otherwise (anonymous requests are no longer exempt). The middleware reuses a single
pooled Redis connection instead of opening a new one per request.

## Problemas conocidos

### SCRUM-089 — Login humano en navegador vuelve a /login tras sign-in

**Estado:** `blocked` (causa original resuelta; bloqueado ahora por SCRUM-095)

Resuelto el 2026-12-23 contra el stack real (sin mocks, `SKIP_AUTH=false`): la causa real era que `frontend/src/app/login/page.tsx` navegaba a `/board` con `router.push` (soft navigation de Next.js), que podía servir una respuesta cacheada por el Router Cache de una visita a `/board` previa al login (redirigida a `/login` por el middleware). El middleware y `requireSession()` sí aceptaban la cookie correctamente — confirmado con `curl` directo. Fix: `window.location.href = "/board"` (navegación dura, fuerza una re-evaluación real). Confirmado con Playwright (Chromium) contra el stack real: el login ya llega a `/board` de forma consistente.

Al llegar más allá del login por primera vez, el mismo e2e destapó un bug **distinto y no relacionado**: ninguna mutación del frontend envía `Idempotency-Key` (lo exige la API real en todo endpoint mutante), así que mover un ticket por drag-and-drop devuelve 400. Registrado como **SCRUM-095**. El job `e2e` sigue sin estar completamente en verde por este motivo nuevo, no por el login.

**Evidencia:**
- Sign-in retorna 200, cookie presente en el header `Set-Cookie`
- `curl` con la cookie real: `GET /board` → 200 con el HTML real del board
- Playwright real: `login()` ya no falla esperando `/board`
- Con el fix de login aplicado, el e2e sigue en rojo por SCRUM-095 (400 en `/tickets/{id}/transition` por falta de `Idempotency-Key`), no por el login
- Último run fallido antes del fix: https://github.com/bergaeduardo/ScrumBoard-AI/actions/runs/47371983628

**Impacto:** El job `e2e` de CI sigue en `continue-on-error: true` hasta que SCRUM-095 se resuelva. Los demás jobs (`test-api`, `test-frontend`, `lint`, `mcp-server-tests`, `mcp-server-smoke`, `yaml-validate`, `docker-build`, `backlog-validate`, `dependency-audit`) son obligatorios y deben estar en verde para cerrar un sprint.

### SCRUM-095 — Ninguna mutación del frontend envía Idempotency-Key

**Estado:** `todo`

Descubierto investigando SCRUM-089 (ver arriba). `frontend/src/lib/api-client.ts` nunca agrega un header `Idempotency-Key` en sus llamadas mutantes (`transitionTicket` y el resto); la API real lo exige en todo endpoint de escritura, así que cualquier mutación real desde la UI (mover tickets, comentarios, etc.) devuelve 400. Estaba enmascarado hasta ahora por SCRUM-089: nunca se había llegado a ejercitar una mutación real desde la UI contra la API real.

---

## License

MIT
