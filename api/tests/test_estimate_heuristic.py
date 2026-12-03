"""SCRUM-061: S/M/L estimation heuristic — POST /tickets/{id}/suggest-estimate"""
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "est-tst"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ticket_dependencies WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users  WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def auth_headers(admin_headers):
    _db_cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post("/agents", json={"name": name, "role_scrum": "po", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        token = resp.json()["token"]
        yield {"Authorization": f"Bearer {token}"}
    _db_cleanup()


async def _make_ticket(files: list[str], prefix: str, conn) -> str:
    tid = f"{_PREFIX}-{prefix}-{uuid.uuid4().hex[:6]}"
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO tickets (id, type, title, files_touched, status) VALUES (%s, 'story', %s, %s::jsonb, 'todo')",
            (tid, f"Ticket {prefix}", str(files).replace("'", '"')),
        )
    conn.commit()
    return tid


async def test_suggest_estimate_buckets(auth_headers):
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        # S: 1 file, 0 deps
        tid_s = await _make_ticket(["api/app/routes/x.py"], "s", conn)
        # M: 4 files, 0 deps
        tid_m = await _make_ticket(
            ["a.py", "b.py", "c.py", "d.py"], "m", conn
        )
        # L: 7 files, 0 deps
        tid_l = await _make_ticket(
            ["a.py", "b.py", "c.py", "d.py", "e.py", "f.py", "g.py"], "l", conn
        )
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for tid, expected in [(tid_s, "S"), (tid_m, "M"), (tid_l, "L")]:
            resp = await client.post(f"/tickets/{tid}/suggest-estimate", headers=auth_headers)
            assert resp.status_code == 200, f"Failed for {tid}: {resp.text}"
            data = resp.json()
            assert "estimate" in data
            assert "reason" in data
            assert data["estimate"] == expected, f"Expected {expected} for {tid}, got {data['estimate']}"


async def test_suggest_estimate_not_found(auth_headers):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/tickets/NONEXISTENT-999/suggest-estimate", headers=auth_headers)
    assert resp.status_code == 404
