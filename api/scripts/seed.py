"""
Seed script — carga datos de ejemplo para probar el UI.
Uso: docker compose exec api python scripts/seed.py
"""
import asyncio
import hashlib
import json
import os
import sys
from datetime import date

sys.path.insert(0, "/app")

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

DB_URL = os.environ.get(
    "DB_URL",
    "postgresql+asyncpg://scrumboard:scrumboard_pass@postgres:5432/scrumboard",
)

engine = create_async_engine(DB_URL, echo=False)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


AGENTS = [
    {"name": "@po",  "role_scrum": "po",  "token": "dev-token-po",  "capabilities": ["planning", "requirements"]},
    {"name": "@dev", "role_scrum": "dev", "token": "dev-token-dev", "capabilities": ["python", "fastapi", "react"]},
    {"name": "@qa",  "role_scrum": "qa",  "token": "dev-token-qa",  "capabilities": ["testing", "playwright"]},
]

TICKETS = [
    # TODO
    {"id": "SEED-001", "type": "feat",  "title": "Diseñar pantalla de login",         "status": "todo",        "estimate": "3"},
    {"id": "SEED-002", "type": "feat",  "title": "Integrar notificaciones push",       "status": "todo",        "estimate": "5"},
    {"id": "SEED-003", "type": "chore", "title": "Actualizar dependencias frontend",   "status": "todo",        "estimate": "1"},
    # IN PROGRESS
    {"id": "SEED-004", "type": "feat",  "title": "Dashboard de métricas de agentes",  "status": "in_progress", "estimate": "5"},
    {"id": "SEED-005", "type": "feat",  "title": "Exportar tickets a CSV",            "status": "in_progress", "estimate": "3"},
    # IN REVIEW
    {"id": "SEED-006", "type": "feat",  "title": "Filtro por etiquetas en Kanban",    "status": "in_review",   "estimate": "2"},
    {"id": "SEED-007", "type": "fix",   "title": "Corregir orden de columnas drag",   "status": "in_review",   "estimate": "1"},
    # BLOCKED
    {"id": "SEED-008", "type": "feat",  "title": "Integración con Slack",             "status": "blocked",     "estimate": "8"},
    # DONE
    {"id": "SEED-009", "type": "feat",  "title": "Kanban Board con drag & drop",      "status": "done",        "estimate": "5"},
    {"id": "SEED-010", "type": "feat",  "title": "SSE board subscriptions",           "status": "done",        "estimate": "3"},
    {"id": "SEED-011", "type": "chore", "title": "Setup Docker Compose",              "status": "done",        "estimate": "2"},
    {"id": "SEED-012", "type": "feat",  "title": "MCP server con 15 tools",           "status": "done",        "estimate": "8"},
]


async def seed():
    async with Session() as db:
        # Clear existing seed data
        await db.execute(text("DELETE FROM tickets WHERE id LIKE 'SEED-%'"))
        await db.execute(text("DELETE FROM agents WHERE name IN ('@po','@dev','@qa')"))
        await db.execute(text("DELETE FROM sprints WHERE goal = 'Sprint Demo'"))
        await db.execute(text("DELETE FROM boards WHERE name = 'ScrumBoard-AI Demo'"))
        await db.commit()

        # Board
        result = await db.execute(
            text("INSERT INTO boards (name) VALUES (:name) RETURNING id"),
            {"name": "ScrumBoard-AI Demo"},
        )
        board_id = result.scalar_one()

        # Sprint
        result = await db.execute(
            text("""
                INSERT INTO sprints (board_id, goal, status, capacity_points, starts_at, ends_at)
                VALUES (:bid, :goal, :status, :cap, :start, :end)
                RETURNING id
            """),
            {"bid": board_id, "goal": "Sprint Demo", "status": "active",
             "cap": 34, "start": date(2026, 11, 25), "end": date(2026, 12, 6)},
        )
        sprint_id = result.scalar_one()

        # Agents
        agent_ids = {}
        for a in AGENTS:
            r = await db.execute(
                text("""
                    INSERT INTO agents (name, role_scrum, token_hash, capabilities)
                    VALUES (:name, :role, :hash, :caps)
                    RETURNING id
                """),
                {
                    "name": a["name"],
                    "role": a["role_scrum"],
                    "hash": _hash(a["token"]),
                    "caps": json.dumps(a["capabilities"]),
                },
            )
            agent_ids[a["name"]] = r.scalar_one()

        # Tickets
        assignees = {
            "in_progress": agent_ids["@dev"],
            "in_review":   agent_ids["@qa"],
            "done":        agent_ids["@dev"],
        }
        for t in TICKETS:
            assignee = assignees.get(t["status"])
            await db.execute(
                text("""
                    INSERT INTO tickets (id, sprint_id, type, title, status, estimate, assignee_id)
                    VALUES (:id, :sid, :type, :title, :status, :est, :assignee)
                """),
                {
                    "id": t["id"], "sid": sprint_id, "type": t["type"],
                    "title": t["title"], "status": t["status"],
                    "est": t["estimate"], "assignee": assignee,
                },
            )

        await db.commit()
        print(f"✓ Board {board_id} | Sprint {sprint_id} | {len(TICKETS)} tickets | {len(AGENTS)} agentes")
        print("  Tokens de prueba:")
        for a in AGENTS:
            print(f"    {a['name']}: Bearer {a['token']}")


if __name__ == "__main__":
    asyncio.run(seed())
