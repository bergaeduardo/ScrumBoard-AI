"""
SCRUM-076 — Red tests: human actor_id bug + authorization bypass.

Must FAIL with current code (commit 3b934a1):

  1. test_human_jwt_actor_id_is_not_none
       routes/tickets.py:~181 coerces agent.id to None when
       isinstance(agent.id, int) is False. Human sub (string) is silently
       discarded; actor_id=None is stored in the event log.

  2. test_human_cannot_approve_unassigned_ticket
       routes/tickets.py passes agent.id (string sub) directly to
       svc.complete(). review_gate checks `actor_id == ticket.assignee_id`
       (string vs int) — always False — so a human can complete any
       in_review ticket they're not assigned to (200 instead of 403).

Do NOT fix production code to make these pass. Fix belongs in a separate commit.
"""
import base64
import time
import uuid

import jwt
import psycopg2
import pytest_asyncio
import respx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from httpx import ASGITransport, AsyncClient, Response

from app.adapters.db import DATABASE_URL
from app.http.middleware.auth import _JWKS_CACHE
from app.main import app

# ---------------------------------------------------------------------------
# Key material — generated once at module load
# ---------------------------------------------------------------------------
_ED_PRIVATE_KEY = Ed25519PrivateKey.generate()
_ED_PUBLIC_KEY = _ED_PRIVATE_KEY.public_key()
_ED_RAW_PUBLIC = _ED_PUBLIC_KEY.public_bytes(Encoding.Raw, PublicFormat.Raw)

_TEST_JWKS = {
    "keys": [
        {
            "kty": "OKP",
            "crv": "Ed25519",
            "x": base64.urlsafe_b64encode(_ED_RAW_PUBLIC).rstrip(b"=").decode(),
            "use": "sig",
            "alg": "EdDSA",
            "kid": "test-key-scrum076",
        }
    ]
}

_TEST_ISSUER = "https://auth.example.com"
_TEST_AUDIENCE = "scrumboard-ai"
_JWKS_URL = "https://auth.example.com/api/auth/jwks"
_HUMAN_SUB = "human-user-scrum076"

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_human_jwt(sub: str = _HUMAN_SUB) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "iat": now, "iss": _TEST_ISSUER, "aud": _TEST_AUDIENCE, "exp": now + 3600},
        _ED_PRIVATE_KEY,
        algorithm="EdDSA",
        headers={"kid": "test-key-scrum076"},
    )


def _human_hdrs(sub: str = _HUMAN_SUB) -> dict:
    return {"Authorization": f"Bearer {_make_human_jwt(sub)}"}


def _agent_hdrs(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'tkt-076-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'tkt-076-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'tkt-076-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.tkt-076-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def agent_token(client, admin_headers):
    _db_cleanup()
    name = f"tkt-076-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201, resp.text
    yield resp.json()["token"]
    _db_cleanup()


async def _create_and_bring_to_in_review(client, agent_token: str, ticket_id: str) -> None:
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": f"Ticket {ticket_id}", "files_touched": []},
        headers={**_agent_hdrs(agent_token), "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201, resp.text

    r = await client.post(f"/tickets/{ticket_id}/claim", headers={**_agent_hdrs(agent_token), "Idempotency-Key": f"idem-claim-{ticket_id}"})
    assert r.status_code == 200, f"claim failed: {r.text}"

    r = await client.post(
        f"/tickets/{ticket_id}/submit_review",
        json={"commit_sha": "deadbeef" * 5},
        headers={**_agent_hdrs(agent_token), "Idempotency-Key": f"idem-submit-{ticket_id}"},
    )
    assert r.status_code == 200, f"submit_review failed: {r.text}"
    assert r.json()["status"] == "in_review", f"expected in_review, got {r.json()['status']}"


# ---------------------------------------------------------------------------
# Test 1 — actor_id must NOT be None for a valid human JWT request
# ---------------------------------------------------------------------------

async def test_human_jwt_actor_id_is_not_none(client, agent_token, monkeypatch):
    """
    When a human JWT is used, the actor_id resolved in the usecase must carry
    the JWT sub — it must NOT be None.

    TODAY FAILS: routes/tickets.py coerces non-int agent.id to None before
    calling the usecase (line ~181):
        actor_id: int | None = agent.id if isinstance(agent.id, int) else None
    The human sub is silently discarded; None is passed to transition_ticket()
    and stored in events.actor_id — the human's identity is lost.
    """
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    _JWKS_CACHE.clear()

    ticket_id = f"tkt-076-{uuid.uuid4().hex[:8]}"

    # Bring ticket to in_progress via agent so the human can transition it
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": f"Ticket {ticket_id}", "files_touched": []},
        headers={**_agent_hdrs(agent_token), "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201, resp.text

    r = await client.post(f"/tickets/{ticket_id}/claim", headers={**_agent_hdrs(agent_token), "Idempotency-Key": f"idem-claim-{ticket_id}"})
    assert r.status_code == 200, f"claim failed: {r.text}"

    # Human calls /transition — the middleware correctly resolves the sub from JWT,
    # but the route must NOT throw it away before passing to the usecase.
    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))
        r_transition = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"status": "todo"},
            headers={**_human_hdrs(), "Idempotency-Key": f"idem-transition-{ticket_id}"},
        )

    # The transition must at minimum reach the usecase (200); if it fails we skip
    # the actor_id check since the route rejected the request for a different reason.
    assert r_transition.status_code == 200, (
        f"Human JWT transition request failed unexpectedly with {r_transition.status_code}: "
        f"{r_transition.text}"
    )

    # Check the event that was written — actor_id must NOT be None
    r_events = await client.get(
        f"/tickets/{ticket_id}/events",
        headers=_agent_hdrs(agent_token),
    )
    assert r_events.status_code == 200, r_events.text

    transition_events = [
        e for e in r_events.json() if e["type"] == "ticket.transitioned"
    ]
    assert transition_events, "Expected at least one ticket.transitioned event"

    actor_id = transition_events[-1]["actor_id"]
    assert actor_id is not None, (
        f"BUG SCRUM-076: actor_id is None for a human JWT transition. "
        f"The human sub '{_HUMAN_SUB}' was lost because routes/tickets.py coerces "
        f"non-int agent.id to None before calling the usecase. "
        f"Fix: preserve the human sub as actor identity instead of silently discarding it."
    )


# ---------------------------------------------------------------------------
# Test 2 — Human JWT must receive 403 when completing a ticket they're not
#           assigned to
# ---------------------------------------------------------------------------

async def test_human_cannot_approve_unassigned_ticket(client, agent_token, monkeypatch):
    """
    A human JWT holder must NOT be able to POST /complete on a ticket assigned
    to another actor. Expected: 403. Current behavior: 200 (bug).

    TODAY FAILS: routes/tickets.py passes agent.id (string sub) directly to
    svc.complete(). review_gate checks `actor_id == ticket.assignee_id` —
    string vs int — which is always False, so no DomainError is raised and
    the human silently completes the ticket belonging to a different agent.
    """
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    _JWKS_CACHE.clear()

    ticket_id = f"tkt-076-{uuid.uuid4().hex[:8]}"
    await _create_and_bring_to_in_review(client, agent_token, ticket_id)

    # Human (not the assignee) tries to approve the ticket
    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))
        r = await client.post(
            f"/tickets/{ticket_id}/complete",
            headers={**_human_hdrs(), "Idempotency-Key": f"idem-complete-{ticket_id}"},
        )

    assert r.status_code == 403, (
        f"BUG SCRUM-076: human JWT was able to complete ticket '{ticket_id}' "
        f"(got {r.status_code}, expected 403). "
        f"The human is not the assignee — routes/tickets.py passes the string sub "
        f"directly to svc.complete() and review_gate(string != int) never fires. "
        f"Fix: reject human actors at /complete unless they are the authorized reviewer."
    )
