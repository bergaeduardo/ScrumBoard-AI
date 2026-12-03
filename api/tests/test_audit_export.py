"""SCRUM-067: GET /audit?format=csv — event audit CSV export"""
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "aud-tst"


def _db_cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM audit_entries WHERE resource_type = 'ticket' AND resource_id LIKE %s", (f"{_PREFIX}-%",))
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
        agent_id = resp.json()["id"]
        headers = {"Authorization": f"Bearer {token}"}

    resource_id = f"{_PREFIX}-ticket-001"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_entries (actor_id, resource_type, resource_id, action, payload) VALUES (%s, 'ticket', %s, 'created', '{}'::json)",
                (agent_id, resource_id),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"headers": headers, "resource_id": resource_id}
    _db_cleanup()


async def test_audit_csv_export(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/audit",
            params={"resource_type": "ticket", "resource_id": setup["resource_id"], "format": "csv"},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    assert "text/csv" in resp.headers.get("content-type", "")
    body = resp.text
    assert "id,actor_id,resource_type,resource_id,action,payload,created_at" in body
    assert "created" in body


async def test_audit_json_default(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            "/audit",
            params={"resource_type": "ticket", "resource_id": setup["resource_id"]},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert isinstance(data["items"], list)
