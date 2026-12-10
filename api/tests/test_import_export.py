import uuid

import psycopg2
import pytest_asyncio
import yaml
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.http.routes.agents import router as agents_router
from app.http.routes.import_export import router as import_export_router
from app.http.routes.tickets import router as tickets_router

_app = FastAPI()
_app.include_router(agents_router)
_app.include_router(tickets_router)
_app.include_router(import_export_router)

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "imp-tst"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def tokens(client, admin_headers):
    _db_cleanup()
    tokens = []
    for _ in range(2):
        name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        tokens.append(resp.json()["token"])
    yield tokens
    _db_cleanup()


def _hdrs(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _yaml_body(ticket_id: str, with_criteria: bool = True) -> str:
    data: dict = {
        "id": ticket_id,
        "type": "story",
        "title": f"Import test {ticket_id}",
        "body": "Test body",
        "estimate": "3",
        "files_touched": ["api/test.py"],
    }
    if with_criteria:
        data["acceptance_criteria"] = [
            {"description": "Should pass tests", "runner": "test", "target": "pytest"},
            {"description": "Should have docs", "runner": "lint", "target": "ruff"},
        ]
    return yaml.dump(data, allow_unicode=True, sort_keys=False)


async def test_import_yaml_creates_ticket_and_criteria(client, tokens):
    tok, _ = tokens
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    idem_key = str(uuid.uuid4())

    resp = await client.post(
        "/import",
        content=_yaml_body(tid),
        headers={**_hdrs(tok), "Content-Type": "application/x-yaml", "Idempotency-Key": idem_key},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["id"] == tid
    assert data["type"] == "story"

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, status FROM tickets WHERE id = %s", (tid,))
            row = cur.fetchone()
            assert row is not None, "Ticket not found in DB"
            assert row[1] == "todo"

            cur.execute("SELECT COUNT(*) FROM acceptance_criteria WHERE ticket_id = %s", (tid,))
            count = cur.fetchone()[0]
            assert count == 2, f"Expected 2 criteria, got {count}"
    finally:
        conn.close()


async def test_idempotency_key_deduplication(client, tokens):
    tok, _ = tokens
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    idem_key = str(uuid.uuid4())
    body = _yaml_body(tid, with_criteria=True)
    hdrs = {**_hdrs(tok), "Content-Type": "application/x-yaml", "Idempotency-Key": idem_key}

    r1 = await client.post("/import", content=body, headers=hdrs)
    assert r1.status_code == 201, r1.text

    r2 = await client.post("/import", content=body, headers=hdrs)
    assert r2.status_code == 200, r2.text
    assert r2.json()["id"] == tid

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM tickets WHERE id = %s", (tid,))
            assert cur.fetchone()[0] == 1, "Duplicate ticket row detected"

            cur.execute("SELECT COUNT(*) FROM acceptance_criteria WHERE ticket_id = %s", (tid,))
            assert cur.fetchone()[0] == 2, "Duplicate criteria rows detected"
    finally:
        conn.close()


async def test_export_yaml_excludes_status(client, tokens):
    tok, _ = tokens
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    idem_key = str(uuid.uuid4())

    r_import = await client.post(
        "/import",
        content=_yaml_body(tid),
        headers={**_hdrs(tok), "Content-Type": "application/x-yaml", "Idempotency-Key": idem_key},
    )
    assert r_import.status_code == 201, r_import.text

    r_export = await client.get(f"/tickets/{tid}/export", headers=_hdrs(tok))
    assert r_export.status_code == 200, r_export.text

    parsed = yaml.safe_load(r_export.content)
    assert "status" not in parsed, f"'status' field must be absent; got keys: {list(parsed.keys())}"
    assert parsed["id"] == tid
    assert parsed["type"] == "story"
    assert "acceptance_criteria" in parsed


async def test_state_transition_writes_event(client, tokens):
    tok, _ = tokens
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"

    resp = await client.post(
        "/tickets",
        json={"id": tid, "type": "story", "title": f"Event test {tid}", "files_touched": []},
        headers={**_hdrs(tok), "Idempotency-Key": f"idem-create-{tid}"},
    )
    assert resp.status_code == 201, resp.text

    r_claim = await client.post(f"/tickets/{tid}/claim", headers={**_hdrs(tok), "Idempotency-Key": f"idem-claim-{tid}"})
    assert r_claim.status_code == 200, r_claim.text
    assert r_claim.json()["status"] == "in_progress"

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT actor_id, type, payload FROM events WHERE ticket_id = %s AND type = 'ticket.claimed'",
                (tid,),
            )
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None, "No ticket.claimed event found"
    actor_id, event_type, payload = row
    assert actor_id is not None, "actor_id must be set"
    assert event_type == "ticket.claimed"
    assert payload is not None, "payload must be present"
