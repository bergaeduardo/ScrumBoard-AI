import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")

_DIM = 1536
_VEC_A = [1.0] + [0.0] * (_DIM - 1)   # unit vector along axis 0
_VEC_B = [0.0, 1.0] + [0.0] * (_DIM - 2)  # unit vector along axis 1 — orthogonal to A


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'srch-tst-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'srch-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.srch-tst-%'")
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

    name = f"srch-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tickets (id, type, title, status, embedding)
                VALUES
                    ('srch-tst-t1', 'story', 'Vector A ticket', 'todo', %s::vector),
                    ('srch-tst-t2', 'story', 'Vector B ticket', 'todo', %s::vector)
                """,
                (str(_VEC_A), str(_VEC_B)),
            )
        conn.commit()
    finally:
        conn.close()

    yield {"headers": headers}
    _db_cleanup()


async def test_search_returns_ranked_results(setup, monkeypatch):
    monkeypatch.setattr(
        "app.adapters.embeddings.get_embedding",
        AsyncMock(return_value=_VEC_A),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/tickets/search",
            json={"query": "test", "top_n": 5},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert len(results) >= 2
    assert results[0]["ticket_id"] == "srch-tst-t1"
    scores = [r["similarity_score"] for r in results]
    assert scores == sorted(scores, reverse=True)


async def test_search_result_schema(setup, monkeypatch):
    monkeypatch.setattr(
        "app.adapters.embeddings.get_embedding",
        AsyncMock(return_value=_VEC_A),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/tickets/search",
            json={"query": "test", "top_n": 5},
            headers=setup["headers"],
        )
    assert resp.status_code == 200
    results = resp.json()["results"]
    assert len(results) >= 1
    for item in results:
        assert {"ticket_id", "title", "status", "similarity_score"} <= set(item.keys())
        assert 0.0 <= item["similarity_score"] <= 1.0


async def test_search_empty_query_rejected(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/tickets/search",
            json={"query": "", "top_n": 5},
            headers=setup["headers"],
        )
    assert resp.status_code == 422


async def test_mcp_search_tickets_tool():
    mcp_server_path = str(Path(__file__).parents[2] / "mcp-server")
    if mcp_server_path not in sys.path:
        sys.path.insert(0, mcp_server_path)

    from tools.tickets import search_tickets

    expected = [
        {"ticket_id": "srch-mcp-t1", "title": "MCP result", "status": "todo", "similarity_score": 0.95}
    ]

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"results": expected}

    mock_async_client = AsyncMock()
    mock_async_client.post.return_value = mock_resp

    mock_ctx = MagicMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_async_client)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("tools.tickets._make_client", return_value=mock_ctx):
        results = await search_tickets("find bugs", top_n=1)

    assert isinstance(results, list)
    assert results[0]["ticket_id"] == "srch-mcp-t1"
    assert {"ticket_id", "title", "status", "similarity_score"} <= set(results[0].keys())
