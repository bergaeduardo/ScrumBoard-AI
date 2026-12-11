import hashlib
import hmac
import json
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio
import respx
from httpx import ASGITransport, AsyncClient, Response

from app.adapters.db import DATABASE_URL, AsyncSessionLocal
from app.main import app
from app.usecases import webhook_dispatcher as dispatcher

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_HOOK_URL = "https://hooks.example.com/receive"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM webhook_deliveries")
            cur.execute("DELETE FROM webhooks")
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'wh-tst-%'")
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards")
            cur.execute("DELETE FROM agents WHERE name LIKE 'wh-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.wh-tst-%'")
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

    name = f"wh-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.post("/boards", json={"name": "wh-board"}, headers=headers)
    assert resp.status_code == 201
    board_id = resp.json()["id"]

    # Create a sprint so the ticket transition has valid sprint context
    resp = await client.post(
        "/sprints",
        json={"board_id": board_id, "goal": "webhook test sprint", "status": "active"},
        headers=headers,
    )
    _sprint_id = resp.json()["id"] if resp.status_code == 201 else None

    # Create a ticket in todo state
    ticket_id = f"wh-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": "Webhook test ticket"},
        headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201

    yield {"token": token, "headers": headers, "ticket_id": ticket_id}
    _db_cleanup()


async def test_register_webhook(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/webhooks",
            json={"url": _HOOK_URL, "secret": "mysecret", "event_filter": "ticket.transitioned"},
            headers=setup["headers"],
        )
    assert resp.status_code == 201
    data = resp.json()
    assert data["url"] == _HOOK_URL
    assert data["event_filter"] == "ticket.transitioned"
    assert "id" in data


@respx.mock
async def test_dispatch_on_transition(setup):
    # Register webhook
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/webhooks",
            json={"url": _HOOK_URL, "secret": "mysecret", "event_filter": "ticket.transitioned"},
            headers=setup["headers"],
        )
    assert resp.status_code == 201

    # Mock outbound call to the webhook endpoint
    route = respx.post(_HOOK_URL).mock(return_value=Response(200))

    # Trigger ticket transition
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/transition",
            json={"status": "in_progress"},
            headers={**setup["headers"], "Idempotency-Key": f"idem-transition-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    # Verify the webhook was called
    assert route.called
    request = route.calls.last.request
    body = json.loads(request.content)
    assert body["ticket_id"] == setup["ticket_id"]
    assert body["new_status"] == "in_progress"

    # Verify HMAC signature
    sig_header = request.headers.get("x-signature-sha256", "")
    expected = "sha256=" + hmac.new(b"mysecret", request.content, hashlib.sha256).hexdigest()
    assert sig_header == expected


@respx.mock
async def test_retry_on_failure(setup):
    # Register webhook
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/webhooks",
            json={"url": _HOOK_URL, "secret": "mysecret", "event_filter": "ticket.transitioned"},
            headers=setup["headers"],
        )
    wh_id = resp.json()["id"]

    # Mock outbound call to fail
    respx.post(_HOOK_URL).mock(return_value=Response(500))

    # Suppress Redis enqueue errors in test environment
    with patch.object(dispatcher, "_enqueue_retry", new=AsyncMock()):
        # Trigger transition → first attempt fails
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post(
                f"/tickets/{setup['ticket_id']}/transition",
                json={"status": "in_progress"},
                headers={**setup["headers"], "Idempotency-Key": f"idem-retry-{setup['ticket_id']}"},
            )

    # Check delivery is in "retrying" state after attempt 1
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, status, attempt_count FROM webhook_deliveries WHERE webhook_id = %s", (wh_id,))
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None
    delivery_id, status, attempt_count = row
    assert status == "retrying"
    assert attempt_count == 1

    # Retry 2 more times → should end as "failed" after max 3 attempts
    with patch.object(dispatcher, "_enqueue_retry", new=AsyncMock()):
        async with AsyncSessionLocal() as db:
            d = await dispatcher.retry_delivery(db, delivery_id)
        assert d.attempt_count == 2

        async with AsyncSessionLocal() as db:
            d = await dispatcher.retry_delivery(db, delivery_id)
        assert d.attempt_count == 3
        assert d.status == "failed"


async def test_delivery_history(setup):
    # Register webhook
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/webhooks",
            json={"url": _HOOK_URL, "secret": "mysecret", "event_filter": "ticket.transitioned"},
            headers=setup["headers"],
        )
    wh_id = resp.json()["id"]

    # Trigger a transition (mock HTTP delivery so it doesn't fail on network)
    with respx.mock:
        respx.post(_HOOK_URL).mock(return_value=Response(200))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post(
                f"/tickets/{setup['ticket_id']}/transition",
                json={"status": "in_progress"},
                headers={**setup["headers"], "Idempotency-Key": f"idem-history-{setup['ticket_id']}"},
            )

    # Fetch delivery history
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(f"/webhooks/{wh_id}/deliveries", headers=setup["headers"])

    assert resp.status_code == 200
    deliveries = resp.json()
    assert len(deliveries) >= 1
    d = deliveries[0]
    assert set(d.keys()) >= {"id", "webhook_id", "event_type", "status", "attempt_count", "last_error"}
    assert d["event_type"] == "ticket.transitioned"
    assert d["status"] == "delivered"
