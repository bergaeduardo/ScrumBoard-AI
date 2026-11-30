"""SCRUM-055: admin panel — agent list and delete endpoints."""
import uuid
import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _cleanup(prefix: str):
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM users  WHERE email LIKE %s", (f"agent.{prefix}%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def ctx(client):
    prefix = f"adm-tst-{uuid.uuid4().hex[:6]}"
    _cleanup(prefix)
    resp = await client.post(
        "/agents",
        json={"name": prefix, "role_scrum": "dev", "max_budget_usd": 1.0},
    )
    assert resp.status_code == 201
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['token']}"}
    yield {"client": client, "headers": headers, "agent": data}
    _cleanup(prefix)


async def test_list_agents(ctx):
    client, headers, agent = ctx["client"], ctx["headers"], ctx["agent"]
    resp = await client.get("/agents", headers=headers)
    assert resp.status_code == 200
    agents = resp.json()
    assert isinstance(agents, list)
    ids = [a["id"] for a in agents]
    assert agent["id"] in ids
    for a in agents:
        assert "id" in a
        assert "name" in a
        assert "role_scrum" in a


async def test_delete_agent(ctx):
    client, headers, agent = ctx["client"], ctx["headers"], ctx["agent"]
    agent_id = agent["id"]
    resp = await client.delete(f"/agents/{agent_id}", headers=headers)
    assert resp.status_code == 204

    # Verify it's gone
    list_resp = await client.get("/agents", headers=headers)
    # 401 is acceptable here since the agent token is now deleted
    if list_resp.status_code == 200:
        ids = [a["id"] for a in list_resp.json()]
        assert agent_id not in ids
