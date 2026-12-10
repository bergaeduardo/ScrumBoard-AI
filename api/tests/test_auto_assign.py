import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_DIM = 1536
_VEC_A = [1.0] + [0.0] * (_DIM - 1)
_VEC_B = [0.0, 1.0] + [0.0] * (_DIM - 2)


def _cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE 'aa-tst-%'")
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'aa-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'aa-tst-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'aa-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.aa-tst-%'")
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

    name = f"aa-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents", json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    agent_id = resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}"}

    yield {"client": client, "headers": headers, "agent_id": agent_id, "name": name}
    _cleanup()


async def _create_ticket(client, headers, ticket_id, embedding=None):
    resp = await client.post(
        "/tickets",
        json={
            "id": ticket_id,
            "type": "feat",
            "title": f"Ticket {ticket_id}",
            "files_touched": [],
        },
        headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201
    if embedding is not None:
        conn = psycopg2.connect(_SYNC_DSN)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE tickets SET embedding = %s::vector WHERE id = %s",
                    (str(embedding), ticket_id),
                )
            conn.commit()
        finally:
            conn.close()


async def test_auto_assign_returns_best_agent(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    ticket_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, headers, ticket_id, embedding=_VEC_A)

    # Give the agent a completed ticket with same-direction embedding
    past_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, headers, past_id, embedding=_VEC_A)

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id) VALUES (%s, %s, %s)",
                (agent_id, "complete", past_id),
            )
        conn.commit()
    finally:
        conn.close()

    resp = await client.post(f"/tickets/{ticket_id}/auto-assign", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["agent_id"] == agent_id
    assert 0.0 <= data["score"] <= 1.0


async def test_score_formula_weights(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    ticket_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, headers, ticket_id, embedding=_VEC_A)

    past_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, headers, past_id, embedding=_VEC_A)

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id) VALUES (%s, %s, %s), (%s, %s, %s)",
                (agent_id, "complete", past_id, agent_id, "reject", "aa-tst-other"),
            )
        conn.commit()
    finally:
        conn.close()

    resp = await client.post(f"/tickets/{ticket_id}/auto-assign", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    # similarity=1.0 (identical vecs), success_rate=0.5 (1 complete, 1 reject)
    # expected score = 0.6*1.0 + 0.4*0.5 = 0.8
    assert abs(data["score"] - 0.8) < 0.01


async def test_no_suitable_agent_returns_404(setup):
    ctx = setup
    client, headers = ctx["client"], ctx["headers"]

    ticket_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    # Ticket embedding along axis A, agent has no completed tickets → centroid empty → similarity=0
    await _create_ticket(client, headers, ticket_id, embedding=_VEC_A)

    resp = await client.post(f"/tickets/{ticket_id}/auto-assign", headers=headers)
    # Agent has no completed tickets → similarity defaults to 0, below 0.5 threshold
    assert resp.status_code == 404
    assert resp.json()["detail"]["reason"] == "no_suitable_agent"


async def test_already_assigned_returns_409(setup):
    ctx = setup
    client, headers, agent_id = ctx["client"], ctx["headers"], ctx["agent_id"]

    ticket_id = f"aa-tst-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, headers, ticket_id)

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE tickets SET assignee_id = %s WHERE id = %s",
                (agent_id, ticket_id),
            )
        conn.commit()
    finally:
        conn.close()

    resp = await client.post(f"/tickets/{ticket_id}/auto-assign", headers=headers)
    assert resp.status_code == 409
    assert resp.json()["detail"]["assignee_id"] == agent_id
