"""GET /sprints/{id}/summary — per-status ticket counts for a sprint."""
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "spsum-tst"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users  WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(admin_headers):
    _db_cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": "po", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        headers = {"Authorization": f"Bearer {resp.json()['token']}"}

        resp = await client.post("/boards", json={"name": f"{_PREFIX}-board"}, headers=headers)
        assert resp.status_code == 201
        board_id = resp.json()["id"]

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, 'summary sprint', 'active') RETURNING id",
                (board_id,),
            )
            sprint_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO tickets (id, type, title, status, sprint_id)
                VALUES
                    (%s, 'story', 'T1', 'todo', %s),
                    (%s, 'story', 'T2', 'in_progress', %s),
                    (%s, 'story', 'T3', 'done', %s),
                    (%s, 'story', 'T4', 'done', %s),
                    (%s, 'story', 'T5', 'blocked', %s)
                """,
                (
                    f"{_PREFIX}-t1", sprint_id,
                    f"{_PREFIX}-t2", sprint_id,
                    f"{_PREFIX}-t3", sprint_id,
                    f"{_PREFIX}-t4", sprint_id,
                    f"{_PREFIX}-t5", sprint_id,
                ),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"headers": headers, "sprint_id": sprint_id}
    _db_cleanup()


async def test_sprint_summary_counts_by_status(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(f"/sprints/{setup['sprint_id']}/summary", headers=setup["headers"])
    assert resp.status_code == 200
    data = resp.json()
    assert data["sprint_id"] == setup["sprint_id"]
    assert data["goal"] == "summary sprint"
    assert data["status"] == "active"
    assert data["todo"] == 1
    assert data["in_progress"] == 1
    assert data["in_review"] == 0
    assert data["done"] == 2
    assert data["blocked"] == 1
    assert data["total"] == 5


async def test_sprint_summary_not_found(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/sprints/999999999/summary", headers=setup["headers"])
    assert resp.status_code == 404
