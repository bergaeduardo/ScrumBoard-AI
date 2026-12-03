"""SCRUM-060: DAG-based sprint planning — POST /boards/{id}/plan-sprint"""
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "dag-tst"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ticket_dependencies WHERE ticket_id LIKE %s OR depends_on_id LIKE %s", (f"{_PREFIX}-%", f"{_PREFIX}-%"))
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
        resp = await client.post("/agents", json={"name": name, "role_scrum": "po", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.post("/boards", json={"name": f"{_PREFIX}-board"}, headers=headers)
        assert resp.status_code == 201
        board_id = resp.json()["id"]

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            # t1 (S=2pts): no deps — eligible
            # t2 (M=3pts): depends on t1 (not done) — blocked
            # t3 (S=2pts): depends on a done ticket — eligible
            # done_ticket: already done
            cur.execute(
                """
                INSERT INTO tickets (id, type, title, estimate, status, sprint_id)
                VALUES
                    (%s, 'story', 'Ticket A', 'S', 'todo',  NULL),
                    (%s, 'story', 'Ticket B', 'M', 'todo',  NULL),
                    (%s, 'story', 'Ticket C', 'S', 'todo',  NULL),
                    (%s, 'story', 'Done ticket', 'S', 'done', NULL)
                """,
                (f"{_PREFIX}-t1", f"{_PREFIX}-t2", f"{_PREFIX}-t3", f"{_PREFIX}-done"),
            )
            # t2 depends on t1 (todo → not done → t2 blocked)
            cur.execute(
                "INSERT INTO ticket_dependencies (ticket_id, depends_on_id) VALUES (%s, %s)",
                (f"{_PREFIX}-t2", f"{_PREFIX}-t1"),
            )
            # t3 depends on done ticket → eligible
            cur.execute(
                "INSERT INTO ticket_dependencies (ticket_id, depends_on_id) VALUES (%s, %s)",
                (f"{_PREFIX}-t3", f"{_PREFIX}-done"),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"board_id": board_id, "token": token, "headers": headers}
    _db_cleanup()


async def test_plan_sprint_returns_ordered_tickets(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/boards/{setup['board_id']}/plan-sprint",
            json={"capacity_points": 20},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "proposed_tickets" in data
    ids = [t["ticket_id"] for t in data["proposed_tickets"]]
    # t1 and t3 are eligible; t2 is not (depends on t1 which is not done)
    assert f"{_PREFIX}-t1" in ids
    assert f"{_PREFIX}-t3" in ids


async def test_plan_sprint_excludes_blocked_by_deps(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/boards/{setup['board_id']}/plan-sprint",
            json={"capacity_points": 20},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    ids = [t["ticket_id"] for t in resp.json()["proposed_tickets"]]
    # t2 depends on t1 (todo, not done) → must not appear
    assert f"{_PREFIX}-t2" not in ids


async def test_plan_sprint_respects_capacity(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/boards/{setup['board_id']}/plan-sprint",
            json={"capacity_points": 2},  # only room for 1 S ticket (2pts)
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_points"] <= 2
    assert len(data["proposed_tickets"]) <= 1
