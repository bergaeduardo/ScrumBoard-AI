"""SCRUM-066: pgvector learnings — retrospective embeds narrative into sprint.goal_embedding"""
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "emb-tst"


def _db_cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE type = 'sprint.retrospective'")
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(admin_headers):
    _db_cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post("/agents", json={"name": name, "role_scrum": "sm", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.post("/boards", json={"name": f"{_PREFIX}-board"}, headers=headers)
        board_id = resp.json()["id"]

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, 'retro embed sprint', 'active') RETURNING id",
                (board_id,),
            )
            sprint_id = cur.fetchone()[0]
            tid = f"{_PREFIX}-{uuid.uuid4().hex[:6]}"
            cur.execute(
                "INSERT INTO tickets (id, type, title, estimate, status, sprint_id) VALUES (%s, 'story', 'Done ticket', 'M', 'done', %s)",
                (tid, sprint_id),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"sprint_id": sprint_id, "headers": headers}
    _db_cleanup()


async def test_retro_stores_embedding(setup):
    sprint_id = setup["sprint_id"]
    mock_vec = [0.5] * 1536

    with patch("app.adapters.llm.generate", new=AsyncMock(return_value="Good sprint!")), \
         patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=mock_vec)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(f"/sprints/{sprint_id}/report", headers=setup["headers"])

    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT goal_embedding FROM sprints WHERE id = %s", (sprint_id,))
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] is not None, "goal_embedding should be set after retrospective"
