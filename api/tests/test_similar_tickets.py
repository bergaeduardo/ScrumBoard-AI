"""SCRUM-065: GET /tickets/{id}/similar — pgvector duplicate detection"""
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "sim-tst"


def _db_cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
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
        resp = await client.post("/agents", json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.post("/boards", json={"name": f"{_PREFIX}-board"}, headers=headers)
        assert resp.status_code == 201

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            t1 = f"{_PREFIX}-t1"
            t2 = f"{_PREFIX}-t2"
            cur.execute(
                "INSERT INTO tickets (id, type, title, status) VALUES (%s, 'story', 'Auth login flow', 'todo')",
                (t1,),
            )
            cur.execute(
                "INSERT INTO tickets (id, type, title, status) VALUES (%s, 'story', 'Auth logout flow', 'todo')",
                (t2,),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"headers": headers, "t1": t1, "t2": t2}
    _db_cleanup()


async def test_similar_returns_list(setup):
    mock_vec = [0.1] * 1536
    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=mock_vec)):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/tickets/{setup['t1']}/similar",
                headers=setup["headers"],
            )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    if data:
        assert "id" in data[0]
        assert "score" in data[0]


async def test_similar_not_found(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/tickets/NONEXISTENT-999/similar", headers=setup["headers"])
    assert resp.status_code == 404
