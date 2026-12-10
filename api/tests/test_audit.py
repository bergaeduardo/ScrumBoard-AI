import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _db_cleanup(prefix: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM audit_entries WHERE resource_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", ("aud-tst-%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", ("agent.aud-tst-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(admin_headers):
    prefix = f"aud-tst-{uuid.uuid4().hex[:6]}"
    _db_cleanup(prefix)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/agents", json={"name": f"aud-tst-{prefix[-6:]}", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        agent = resp.json()
        headers = {"Authorization": f"Bearer {agent['token']}"}

        ticket_id = f"{prefix}-t1"
        resp = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "Audit test ticket"},
            headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201

    yield {"agent_id": agent["id"], "headers": headers, "ticket_id": ticket_id, "prefix": prefix}
    _db_cleanup(prefix)


# AC1: ticket status transition writes AuditEntry
async def test_ticket_transition_writes_audit_entry(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/claim",
            json={"actor_id": setup["agent_id"]},
            headers={**setup["headers"], "Idempotency-Key": f"idem-claim-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT action, resource_type FROM audit_entries WHERE resource_id = %s",
                (setup["ticket_id"],),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    actions = [r[0] for r in rows]
    resource_types = [r[1] for r in rows]
    assert "claimed" in actions
    assert all(rt == "ticket" for rt in resource_types)


# AC2: GET /audit?resource_type=ticket&resource_id={id} returns paginated entries
async def test_query_audit_by_resource(setup):
    # Insert a known audit entry
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_entries (actor_id, resource_type, resource_id, action, payload) VALUES (%s, 'ticket', %s, 'claimed', '{}'::json)",
                (setup["agent_id"], setup["ticket_id"]),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/audit",
            params={"resource_type": "ticket", "resource_id": setup["ticket_id"]},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert isinstance(data["items"], list)
    assert len(data["items"]) >= 1
    assert data["items"][0]["resource_id"] == setup["ticket_id"]


# AC3: unknown resource_id returns 200 with empty items list
async def test_audit_empty_result_ok(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/audit",
            params={"resource_type": "ticket", "resource_id": "NONEXISTENT-9999"},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []


# AC4: no PUT or DELETE endpoint for audit entries
async def test_audit_entries_are_immutable(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        put_resp = await client.put("/audit/1", headers=setup["headers"])
        delete_resp = await client.delete("/audit/1", headers=setup["headers"])
    # 404 = route doesn't exist; 405 = route exists but method not allowed — both prove immutability
    assert put_resp.status_code in (404, 405)
    assert delete_resp.status_code in (404, 405)
