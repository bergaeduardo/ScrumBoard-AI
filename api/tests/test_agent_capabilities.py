import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_DIM = 1536
_VEC_A = [1.0] + [0.0] * (_DIM - 1)


def _cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE 'cap-tst-%'")
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'cap-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'cap-tst-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'cap-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.cap-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def setup(client, admin_headers):
    _cleanup()

    name = f"cap-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents", json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    agent_id = resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}"}

    yield {"client": client, "headers": headers, "agent_id": agent_id}
    _cleanup()


async def test_patch_capabilities_stores_tags(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    resp = await client.patch(
        f"/agents/{agent_id}/capabilities",
        json={"skills": ["python", "fastapi", "sqlalchemy"]},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_id"] == agent_id
    assert set(data["skills"]) == {"python", "fastapi", "sqlalchemy"}


async def test_get_capabilities_returns_tags(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    await client.patch(
        f"/agents/{agent_id}/capabilities",
        json={"skills": ["react", "typescript"]},
        headers=headers,
    )

    resp = await client.get(f"/agents/{agent_id}/capabilities", headers=headers)
    assert resp.status_code == 200
    assert set(resp.json()["skills"]) == {"react", "typescript"}


async def test_capability_boost_in_auto_assign(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    # Give the agent a matching skill
    await client.patch(
        f"/agents/{agent_id}/capabilities",
        json={"skills": ["python"]},
        headers=headers,
    )

    # Give the agent a completed ticket for embedding centroid
    past_id = f"cap-tst-{uuid.uuid4().hex[:8]}"
    await client.post(
        "/tickets",
        json={"id": past_id, "type": "feat", "title": f"Past {past_id}", "files_touched": []},
        headers={**headers, "Idempotency-Key": f"idem-create-{past_id}"},
    )
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tickets SET embedding = %s::vector WHERE id = %s",
                (str(_VEC_A), past_id),
            )
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id) VALUES (%s, %s, %s)",
                (agent_id, "complete", past_id),
            )
        conn.commit()
    finally:
        conn.close()

    # Create target ticket with required_skills matching agent's capability
    ticket_id = f"cap-tst-{uuid.uuid4().hex[:8]}"
    await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "feat", "title": f"Target {ticket_id}", "files_touched": []},
        headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tickets SET embedding = %s::vector, required_skills = %s WHERE id = %s",
                (str(_VEC_A), '["python"]', ticket_id),
            )
        conn.commit()
    finally:
        conn.close()

    resp = await client.post(f"/tickets/{ticket_id}/auto-assign", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_id"] == agent_id
    # success_rate = 1 complete / (1+0) = 1.0
    # score = 0.6*1.0 + 0.4*1.0 + 0.1*1 = 1.1 (1 matching skill)
    assert abs(data["score"] - 1.1) < 0.02


async def test_migration_0008_adds_capabilities_column(setup):
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name = 'agents' AND column_name = 'capabilities'"
            )
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == "capabilities"
    assert "json" in row[1].lower()
