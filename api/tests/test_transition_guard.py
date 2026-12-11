"""
SCRUM-074 — Transition guard: red tests (must FAIL before fix).

The generic POST /tickets/{id}/transition endpoint bypasses the review gate
and allows transitions that should be forbidden:
  - Any actor can transition directly to `done` (skips review_gate check)
  - `in_review` → `in_progress` is allowed without going through /reject

Both assertions below expect 422; both currently return 200 (the bug).
"""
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
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'tkt-074-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'tkt-074-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.tkt-074-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def tokens(client, admin_headers):
    _db_cleanup()
    tokens = []
    for _ in range(2):
        name = f"tkt-074-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201, resp.text
        tokens.append(resp.json()["token"])
    yield tokens
    _db_cleanup()


def _hdrs(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_ticket(client, token: str, ticket_id: str) -> dict:
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": f"Ticket {ticket_id}", "files_touched": []},
        headers={**_hdrs(token), "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _bring_to_in_review(client, token_assignee: str, ticket_id: str) -> None:
    r = await client.post(f"/tickets/{ticket_id}/claim", headers={**_hdrs(token_assignee), "Idempotency-Key": f"idem-claim-{ticket_id}"})
    assert r.status_code == 200, f"claim failed: {r.text}"
    r = await client.post(
        f"/tickets/{ticket_id}/submit_review",
        json={"commit_sha": "deadbeef" * 5},
        headers={**_hdrs(token_assignee), "Idempotency-Key": f"idem-submit-{ticket_id}"},
    )
    assert r.status_code == 200, f"submit_review failed: {r.text}"
    assert r.json()["status"] == "in_review"


async def test_generic_transition_cannot_complete(client, tokens):
    """
    The /transition endpoint must reject attempts to reach `done` directly
    and must not allow in_review→in_progress (that path belongs to /reject).

    Both asserts expect 422. With the current buggy code they return 200,
    so this test FAILS — confirming the bypass exists.
    """
    tok_a, tok_b = tokens

    # ── Case 1: transition to `done` bypasses review_gate ──────────────────
    tid1 = f"tkt-074-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, tok_a, tid1)
    await _bring_to_in_review(client, tok_a, tid1)

    # tok_b is NOT the assignee — review_gate would allow /complete.
    # But /transition should refuse `done` as a target entirely.
    r_done = await client.post(
        f"/tickets/{tid1}/transition",
        json={"status": "done"},
        headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-transition-done-{tid1}"},
    )
    assert r_done.status_code == 422, (
        f"BUG SCRUM-074: /transition accepted status=done (got {r_done.status_code}). "
        "Generic transition must not allow reaching `done`."
    )

    # ── Case 2: in_review → in_progress bypasses reject flow ───────────────
    tid2 = f"tkt-074-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, tok_a, tid2)
    await _bring_to_in_review(client, tok_a, tid2)

    r_back = await client.post(
        f"/tickets/{tid2}/transition",
        json={"status": "in_progress"},
        headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-transition-back-{tid2}"},
    )
    assert r_back.status_code == 422, (
        f"BUG SCRUM-074: /transition accepted in_review→in_progress (got {r_back.status_code}). "
        "Moving a ticket back from in_review must go through /reject."
    )
