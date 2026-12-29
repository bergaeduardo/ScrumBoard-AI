"""SCRUM-102: columna priority en tickets (migración 0016) + POST /tickets.

A diferencia de test_migrations.py, este test NO dropea tablas: corre
`alembic upgrade head` sobre la base de datos existente (tal como la describe el
criterio de aceptación), seguro de correr contra un stack de dev con datos reales.
"""
import subprocess
import uuid
from pathlib import Path

import psycopg2
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.http.routes.agents import router as agents_router
from app.http.routes.tickets import router as tickets_router

_app = FastAPI()
_app.include_router(agents_router)
_app.include_router(tickets_router)

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "prio-tst"
ALEMBIC_DIR = Path(__file__).resolve().parents[1]  # api/


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as c:
        yield c


def test_migration_adds_priority_column():
    result = subprocess.run(
        ["python", "-m", "alembic", "upgrade", "head"],
        cwd=str(ALEMBIC_DIR),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stderr}"

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT is_nullable, column_default FROM information_schema.columns "
                "WHERE table_name = 'tickets' AND column_name = 'priority'"
            )
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None, "tickets.priority column does not exist after upgrade head"
    is_nullable, column_default = row
    assert is_nullable == "YES"
    assert column_default is not None and "medium" in column_default


async def test_create_ticket_with_priority(client, admin_headers):
    _cleanup()
    name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    agent_resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert agent_resp.status_code == 201, agent_resp.text
    token = agent_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    create_resp = await client.post(
        "/tickets",
        json={"id": tid, "type": "story", "title": "Priority test", "priority": "high"},
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert create_resp.status_code == 201, create_resp.text
    assert create_resp.json()["priority"] == "high"

    get_resp = await client.get(f"/tickets/{tid}", headers=headers)
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["priority"] == "high"

    _cleanup()
