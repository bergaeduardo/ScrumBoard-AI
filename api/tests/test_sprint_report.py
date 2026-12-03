import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters import llm as llm_adapter
from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_MCP_PATH = str(Path(__file__).resolve().parents[2] / "mcp-server")
_MOCK_NARRATIVE = "The team delivered well this sprint. Rework was minimal. Next sprint, focus on reducing blockers."


def _db_cleanup(prefix: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM audit_entries WHERE resource_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{prefix}%",))
            cur.execute("DELETE FROM sprints WHERE goal LIKE %s", ("rpt-tst-%",))
            cur.execute("DELETE FROM boards WHERE name LIKE %s", ("rpt-board-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", ("rpt-tst-%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", ("agent.rpt-tst-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(monkeypatch, admin_headers):
    prefix = f"rpt-tst-{uuid.uuid4().hex[:6]}"
    _db_cleanup(prefix)

    # Mock the LLM to avoid real API calls
    monkeypatch.setattr(llm_adapter, "generate", AsyncMock(return_value=_MOCK_NARRATIVE))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/agents", json={"name": f"rpt-tst-{prefix[-6:]}", "role_scrum": "po", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        agent = resp.json()
        headers = {"Authorization": f"Bearer {agent['token']}"}

        resp = await client.post("/boards", json={"name": f"rpt-board-{prefix[-6:]}"}, headers=headers)
        assert resp.status_code == 201
        board_id = resp.json()["id"]

        resp = await client.post(f"/boards/{board_id}/sprints", json={"name": f"rpt-tst-{prefix[-6:]}"}, headers=headers)
        assert resp.status_code == 201
        sprint_id = resp.json()["id"]

        # Insert tickets directly — one done (M=3pts), one blocked
        conn = psycopg2.connect(_SYNC_DSN)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO tickets (id, type, title, estimate, status, sprint_id, rework_count)
                    VALUES
                        (%s, 'story', 'Done ticket', 'M', 'done', %s, 0),
                        (%s, 'story', 'Blocked ticket', 'S', 'blocked', %s, 0)
                    """,
                    (f"{prefix}-t1", sprint_id, f"{prefix}-t2", sprint_id),
                )
            conn.commit()
        finally:
            conn.close()

    yield {"headers": headers, "sprint_id": sprint_id, "prefix": prefix}
    _db_cleanup(prefix)


# AC1: POST /sprints/{id}/report returns required schema
async def test_report_schema(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(f"/sprints/{setup['sprint_id']}/report", headers=setup["headers"])
    assert resp.status_code == 200
    data = resp.json()
    assert set(data.keys()) >= {"sprint_id", "velocity_points", "rework_rate", "top_blockers", "ai_narrative"}
    assert isinstance(data["velocity_points"], int)
    assert isinstance(data["rework_rate"], float)
    assert isinstance(data["top_blockers"], list)
    assert isinstance(data["ai_narrative"], str)
    assert data["ai_narrative"] == _MOCK_NARRATIVE


# AC2: velocity_points equals sum of estimate_points for done tickets
async def test_report_velocity_calculation(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(f"/sprints/{setup['sprint_id']}/report", headers=setup["headers"])
    assert resp.status_code == 200
    data = resp.json()
    # 1 done ticket with estimate M = 3 points
    assert data["velocity_points"] == 3


# AC3: 404 when sprint_id does not exist
async def test_report_sprint_not_found(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/sprints/99999999/report", headers=setup["headers"])
    assert resp.status_code == 404


# AC4: MCP tool generate_sprint_report wraps POST /sprints/{id}/report
async def test_mcp_generate_sprint_report_tool():
    if _MCP_PATH not in sys.path:
        sys.path.insert(0, _MCP_PATH)

    from tools.sprints import generate_sprint_report  # noqa: PLC0415

    expected = {
        "sprint_id": 1,
        "velocity_points": 8,
        "rework_rate": 0.1,
        "top_blockers": [],
        "ai_narrative": _MOCK_NARRATIVE,
    }

    mock_response = MagicMock()
    mock_response.json.return_value = expected
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    import tools.sprints as sprints_mod  # noqa: PLC0415

    original = sprints_mod._make_client
    sprints_mod._make_client = lambda: mock_client
    try:
        result = await generate_sprint_report(1)
    finally:
        sprints_mod._make_client = original

    assert result == expected
