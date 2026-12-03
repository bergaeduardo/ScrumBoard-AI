import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")

# 1536-dim unit vectors for deterministic cosine similarity
_DIM = 1536
_E1 = [1.0] + [0.0] * (_DIM - 1)         # parallel to goal → similarity = 1.0
_E2 = [0.9] + [0.1] + [0.0] * (_DIM - 2)  # close to goal → ~0.994
_E3 = [0.0, 1.0] + [0.0] * (_DIM - 2)    # orthogonal → similarity = 0.0


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'spl-tst-%'")
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards")
            cur.execute("DELETE FROM agents WHERE name LIKE 'spl-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.spl-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def setup(client, admin_headers):
    _db_cleanup()

    # Create agent token
    name = f"spl-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "po", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create board
    resp = await client.post("/boards", json={"name": "spl-board"}, headers=headers)
    assert resp.status_code == 201
    board_id = resp.json()["id"]

    # Create sprint with goal_embedding
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO sprints (board_id, goal, status, goal_embedding)
                VALUES (%s, 'AI sprint planning', 'planned', %s::vector)
                RETURNING id
                """,
                (board_id, str(_E1)),
            )
            sprint_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    # Create tickets with known embeddings via psycopg2
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tickets (id, type, title, estimate, status, sprint_id, embedding)
                VALUES
                    ('spl-tst-t1', 'story', 'Ticket high sim', 'M', 'todo', NULL, %s::vector),
                    ('spl-tst-t2', 'story', 'Ticket med sim',  'L', 'todo', NULL, %s::vector),
                    ('spl-tst-t3', 'story', 'Ticket low sim',  'S', 'todo', NULL, %s::vector),
                    ('spl-tst-t4', 'story', 'Ticket in sprint','S', 'todo', %s,   %s::vector)
                """,
                (str(_E1), str(_E2), str(_E3), sprint_id, str(_E1)),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"token": token, "headers": headers, "sprint_id": sprint_id}
    _db_cleanup()


async def test_suggest_tickets_ranked_by_similarity(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/sprints/{setup['sprint_id']}/suggest-tickets",
            json={"top_n": 5},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    results = resp.json()
    # Only unassigned tickets returned (spl-tst-t4 is IN the sprint)
    ids = [r["ticket_id"] for r in results]
    assert "spl-tst-t4" not in ids
    assert len(results) == 3
    # Ranked by similarity descending
    scores = [r["similarity_score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    # spl-tst-t1 (parallel to goal) is first
    assert results[0]["ticket_id"] == "spl-tst-t1"


async def test_suggestion_schema(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/sprints/{setup['sprint_id']}/suggest-tickets",
            json={"top_n": 1},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    item = resp.json()[0]
    assert set(item.keys()) >= {"ticket_id", "title", "similarity_score", "estimated_points"}
    assert isinstance(item["similarity_score"], float)
    assert isinstance(item["estimated_points"], int)
    assert item["estimated_points"] == 3  # spl-tst-t1 has estimate "M" → 3 pts


async def test_find_related_tickets(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/tickets/find-related",
            json={"ticket_id": "spl-tst-t1", "threshold": 0.80, "top_n": 10},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    results = resp.json()
    ids = [r["ticket_id"] for r in results]
    # spl-tst-t2 is close (cosine ~0.994 > 0.80), spl-tst-t3 is orthogonal (0.0 < 0.80)
    assert "spl-tst-t2" in ids
    assert "spl-tst-t3" not in ids
    assert "spl-tst-t1" not in ids  # ticket itself excluded


async def test_suggest_tickets_sprint_not_found(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/sprints/999999/suggest-tickets",
            json={"top_n": 5},
            headers=setup["headers"],
        )
    assert resp.status_code == 404
