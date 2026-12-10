import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE 'cd-tst-%'")
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'cd-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'cd-tst-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'cd-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.cd-tst-%'")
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

    name = f"cd-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents", json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    agent_id = resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}"}

    yield {"client": client, "headers": headers, "agent_id": agent_id}
    _cleanup()


async def _make_ticket(client, headers, ticket_id: str, files: list[str]):
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "feat", "title": f"Ticket {ticket_id}", "files_touched": files},
        headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201


async def test_overlapping_scope_blocked(setup):
    ctx = setup
    client, headers = ctx["client"], ctx["headers"]

    t1 = f"cd-tst-{uuid.uuid4().hex[:8]}"
    t2 = f"cd-tst-{uuid.uuid4().hex[:8]}"

    await _make_ticket(client, headers, t1, ["api/app/domain/models.py"])
    await _make_ticket(client, headers, t2, ["api/app/domain/models.py"])

    # Claim t1 → in_progress
    resp = await client.post(f"/tickets/{t1}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t1}"})
    assert resp.status_code == 200

    # Claim t2 → should 409 (same file)
    resp = await client.post(f"/tickets/{t2}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t2}"})
    assert resp.status_code == 409
    assert "conflict" in resp.json()["detail"].lower()


async def test_prefix_overlap_detection(setup):
    ctx = setup
    client, headers = ctx["client"], ctx["headers"]

    t1 = f"cd-tst-{uuid.uuid4().hex[:8]}"
    t2 = f"cd-tst-{uuid.uuid4().hex[:8]}"

    # t1 uses a directory path, t2 uses a file inside that directory
    await _make_ticket(client, headers, t1, ["api/app/domain/"])
    await _make_ticket(client, headers, t2, ["api/app/domain/models.py"])

    resp = await client.post(f"/tickets/{t1}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t1}"})
    assert resp.status_code == 200

    resp = await client.post(f"/tickets/{t2}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t2}"})
    assert resp.status_code == 409


async def test_non_overlapping_scope_allowed(setup):
    ctx = setup
    client, headers = ctx["client"], ctx["headers"]

    t1 = f"cd-tst-{uuid.uuid4().hex[:8]}"
    t2 = f"cd-tst-{uuid.uuid4().hex[:8]}"

    await _make_ticket(client, headers, t1, ["api/app/http/routes/boards.py"])
    await _make_ticket(client, headers, t2, ["frontend/src/components/kanban/"])

    resp = await client.post(f"/tickets/{t1}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t1}"})
    assert resp.status_code == 200

    resp = await client.post(f"/tickets/{t2}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t2}"})
    assert resp.status_code == 200


async def test_conflict_bypass_env_var(setup, monkeypatch):
    ctx = setup
    client, headers = ctx["client"], ctx["headers"]

    t1 = f"cd-tst-{uuid.uuid4().hex[:8]}"
    t2 = f"cd-tst-{uuid.uuid4().hex[:8]}"

    await _make_ticket(client, headers, t1, ["api/app/domain/models.py"])
    await _make_ticket(client, headers, t2, ["api/app/domain/models.py"])

    resp = await client.post(f"/tickets/{t1}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t1}"})
    assert resp.status_code == 200

    monkeypatch.setenv("SKIP_CONFLICT_CHECK", "true")

    resp = await client.post(f"/tickets/{t2}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t2}"})
    assert resp.status_code == 200
