import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards")
            cur.execute("DELETE FROM agents WHERE name LIKE 'boards-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.boards-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def token(client, admin_headers):
    _db_cleanup()
    name = f"boards-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    tok = resp.json()["token"]
    yield tok
    _db_cleanup()


async def test_board_crud(client, token):
    hdrs = {"Authorization": f"Bearer {token}"}

    r = await client.post("/boards", json={"name": "Board Alpha"}, headers=hdrs)
    assert r.status_code == 201
    d = r.json()
    assert d["name"] == "Board Alpha"
    assert "id" in d
    board_id = d["id"]

    r2 = await client.get("/boards", headers=hdrs)
    assert r2.status_code == 200
    ids = [b["id"] for b in r2.json()]
    assert board_id in ids


async def test_create_sprint(client, token):
    hdrs = {"Authorization": f"Bearer {token}"}

    r = await client.post("/boards", json={"name": "Board Beta"}, headers=hdrs)
    assert r.status_code == 201
    board_id = r.json()["id"]

    r2 = await client.post(
        f"/boards/{board_id}/sprints",
        json={"name": "Sprint One", "start_date": "2026-01-01", "end_date": "2026-01-14"},
        headers=hdrs,
    )
    assert r2.status_code == 201
    d = r2.json()
    assert d["status"] == "planned"
    assert isinstance(d["capacity_points"], int)


async def test_get_sprint_metrics(client, token):
    hdrs = {"Authorization": f"Bearer {token}"}

    r = await client.post("/boards", json={"name": "Metrics Board"}, headers=hdrs)
    board_id = r.json()["id"]

    r2 = await client.post(
        f"/boards/{board_id}/sprints",
        json={"name": "Metrics Sprint"},
        headers=hdrs,
    )
    sprint_id = r2.json()["id"]

    r3 = await client.get(f"/boards/{board_id}/sprints/{sprint_id}", headers=hdrs)
    assert r3.status_code == 200
    d = r3.json()
    assert "active_ticket_count" in d
    assert "consumed_budget_usd" in d
    assert d["active_ticket_count"] == 0
    assert float(d["consumed_budget_usd"]) == 0.0


async def test_openapi_schema_valid(client):
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    schema = r.json()
    assert schema["info"]["title"] == "ScrumBoard-AI API"
    paths = schema["paths"]
    assert "/boards" in paths
    assert "/boards/{board_id}/sprints" in paths
    assert "/boards/{board_id}/sprints/{sprint_id}" in paths
