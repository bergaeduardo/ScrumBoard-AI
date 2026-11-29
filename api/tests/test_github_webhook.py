import hashlib
import hmac
import json
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.http.routes import github as github_route
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_TEST_SECRET = "test-github-secret-abc123"


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _make_push_payload(ticket_id: str = "SCRUM-001") -> dict:
    return {
        "ref": "refs/heads/main",
        "commits": [{"id": "abc123def456", "message": f"fix: implement {ticket_id}"}],
    }


def _db_cleanup(delivery_prefix: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM github_events WHERE delivery_id LIKE %s", (f"{delivery_prefix}%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client(monkeypatch):
    monkeypatch.setattr(github_route, "_SECRET", _TEST_SECRET)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture(autouse=True)
def cleanup():
    prefix = "gh-tst-"
    yield
    _db_cleanup(prefix)


# AC1: bad signature → 401
async def test_invalid_signature_rejected(client):
    payload = json.dumps(_make_push_payload()).encode()
    resp = await client.post(
        "/github/webhook",
        content=payload,
        headers={
            "X-Hub-Signature-256": "sha256=invalidsignature",
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": f"gh-tst-{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 401


# AC2: valid event is persisted
async def test_valid_event_persisted(client):
    delivery_id = f"gh-tst-{uuid.uuid4().hex[:8]}"
    payload_dict = _make_push_payload()
    body = json.dumps(payload_dict).encode()
    sig = _sign(_TEST_SECRET, body)

    resp = await client.post(
        "/github/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": sig,
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": delivery_id,
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT event_type, delivery_id FROM github_events WHERE delivery_id = %s",
                (delivery_id,),
            )
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == "push"
    assert row[1] == delivery_id


# AC3: valid signature → 200 with {status: accepted}
async def test_accepted_response_schema(client):
    payload_dict = {"action": "opened", "pull_request": {"number": 1}}
    body = json.dumps(payload_dict).encode()
    sig = _sign(_TEST_SECRET, body)

    resp = await client.post(
        "/github/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": sig,
            "X-GitHub-Event": "pull_request",
            "X-GitHub-Delivery": f"gh-tst-{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "accepted"}


# AC4: missing signature header → 401
async def test_missing_signature_rejected(client):
    body = json.dumps(_make_push_payload()).encode()
    resp = await client.post(
        "/github/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": f"gh-tst-{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 401
