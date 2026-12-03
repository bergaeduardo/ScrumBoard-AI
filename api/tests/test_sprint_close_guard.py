"""SCRUM-062: Sprint close guard — PATCH /sprints/{id} with status=closed"""
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "clg-tst"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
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
        resp = await client.post("/agents", json={"name": name, "role_scrum": "qa", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        token = resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.post("/boards", json={"name": f"{_PREFIX}-board"}, headers=headers)
        board_id = resp.json()["id"]

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, 'test sprint', 'active') RETURNING id",
                (board_id,),
            )
            sprint_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    yield {"sprint_id": sprint_id, "headers": headers}
    _db_cleanup()


async def test_close_sprint_all_verified(setup):
    sprint_id = setup["sprint_id"]
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            tid = f"{_PREFIX}-done-{uuid.uuid4().hex[:6]}"
            cur.execute(
                "INSERT INTO tickets (id, type, title, status, sprint_id) VALUES (%s, 'story', 'Done', 'done', %s)",
                (tid, sprint_id),
            )
            # Criterion with passed=True
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target, passed) VALUES (%s, 'desc', 'pytest', 'tests/test_x.py::t', true)",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch(
            f"/sprints/{sprint_id}",
            json={"status": "closed"},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"


async def test_close_sprint_blocked_by_unverified_criteria(setup):
    sprint_id = setup["sprint_id"]
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            tid = f"{_PREFIX}-unverified-{uuid.uuid4().hex[:6]}"
            cur.execute(
                "INSERT INTO tickets (id, type, title, status, sprint_id) VALUES (%s, 'story', 'Done', 'done', %s)",
                (tid, sprint_id),
            )
            # Criterion with passed=NULL (unverified)
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target, passed) VALUES (%s, 'desc', 'pytest', 'tests/test_x.py::t', NULL)",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.patch(
            f"/sprints/{sprint_id}",
            json={"status": "closed"},
            headers=setup["headers"],
        )
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert "blocked_tickets" in detail
    assert tid in detail["blocked_tickets"]


async def test_patch_sprint_other_statuses_bypass_guard(setup):
    sprint_id = setup["sprint_id"]
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            tid = f"{_PREFIX}-inprog-{uuid.uuid4().hex[:6]}"
            cur.execute(
                "INSERT INTO tickets (id, type, title, status, sprint_id) VALUES (%s, 'story', 'In Progress', 'in_progress', %s)",
                (tid, sprint_id),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Setting to 'active' should NOT trigger the guard
        resp = await client.patch(
            f"/sprints/{sprint_id}",
            json={"status": "active"},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
