import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_MCP_PATH = str(Path(__file__).resolve().parents[2] / "mcp-server")


def _db_cleanup(agent_name_prefix: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE 'ap-tst-%'")
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'ap-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'ap-tst-%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{agent_name_prefix}%'")
            cur.execute(f"DELETE FROM users WHERE email LIKE 'agent.{agent_name_prefix}%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(admin_headers):
    prefix = f"ap-tst-{uuid.uuid4().hex[:6]}"
    _db_cleanup(prefix)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Create two agents: assignee and reviewer
        resp = await client.post("/agents", json={"name": f"{prefix}-dev", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        dev = resp.json()
        dev_headers = {"Authorization": f"Bearer {dev['token']}"}

        resp = await client.post("/agents", json={"name": f"{prefix}-qa", "role_scrum": "qa", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        qa = resp.json()
        qa_headers = {"Authorization": f"Bearer {qa['token']}"}

        # Create a ticket
        ticket_id = f"ap-tst-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "Agent perf test ticket"},
            headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201

    yield {
        "prefix": prefix,
        "dev_id": dev["id"],
        "dev_headers": dev_headers,
        "qa_id": qa["id"],
        "qa_headers": qa_headers,
        "ticket_id": ticket_id,
    }
    _db_cleanup(prefix)


# AC1: claim transition writes AgentAction row
async def test_state_transitions_write_agent_actions(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/claim",
            json={"actor_id": setup["dev_id"]},
            headers={**setup["dev_headers"], "Idempotency-Key": f"idem-claim-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT action FROM agent_actions WHERE agent_id = %s AND ticket_id = %s",
                (setup["dev_id"], setup["ticket_id"]),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    actions = [r[0] for r in rows]
    assert "claim" in actions


# AC2: GET /agents/{id}/stats returns expected schema
async def test_get_agent_stats_schema(setup):
    # Insert claim + complete rows directly
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id) VALUES (%s, 'claim', %s), (%s, 'complete', %s)",
                (setup["dev_id"], setup["ticket_id"], setup["dev_id"], setup["ticket_id"]),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(
            f"/agents/{setup['dev_id']}/stats",
            headers=setup["dev_headers"],
        )
    assert resp.status_code == 200
    data = resp.json()
    assert set(data.keys()) >= {"agent_id", "claimed", "completed", "rejected", "avg_seconds_to_complete"}
    assert data["agent_id"] == setup["dev_id"]
    assert isinstance(data["claimed"], int)
    assert isinstance(data["completed"], int)
    assert isinstance(data["rejected"], int)


# AC3: 404 when agent_id does not exist
async def test_get_agent_stats_not_found(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/agents/99999999/stats", headers=setup["dev_headers"])
    assert resp.status_code == 404


# AC4: MCP tool get_agent_stats wraps GET /agents/{id}/stats
async def test_mcp_get_agent_stats_tool():
    if _MCP_PATH not in sys.path:
        sys.path.insert(0, _MCP_PATH)

    from tools.agents import get_agent_stats

    expected = {"agent_id": 1, "claimed": 3, "completed": 2, "rejected": 1, "avg_seconds_to_complete": 42.0}

    mock_response = MagicMock()
    mock_response.json.return_value = expected
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    import tools.agents as agents_mod

    original = agents_mod._make_client
    agents_mod._make_client = lambda: mock_client
    try:
        result = await get_agent_stats(1)
    finally:
        agents_mod._make_client = original

    assert result == expected
