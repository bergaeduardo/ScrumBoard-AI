"""SCRUM-104 — panel de ticket editable para el humano.

Reglas de producto (ver backlog/SCRUM-104.yaml):
  - Un humano puede desbloquear (blocked->todo) y cancelar (desde
    todo/in_progress/blocked) un ticket, y cada acción escribe un Event real.
  - Ningún actor humano puede llevar un ticket a done sin pasar por /verify:
    ya garantizado por el código actual (isinstance(agent.id, int) en
    /complete, y "done" reservado fuera de /transition) — este test lo
    confirma explícitamente en vez de asumirlo.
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
            "kid": "test-key-scrum104",
        }
    ]
}

_TEST_ISSUER = "https://auth.example.com"
_TEST_AUDIENCE = "scrumboard-ai"
_JWKS_URL = "https://auth.example.com/api/auth/jwks"
_HUMAN_SUB = "human-user-scrum104"
_PREFIX = "tkt-104"

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _make_human_jwt(sub: str = _HUMAN_SUB) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": sub, "iat": now, "iss": _TEST_ISSUER, "aud": _TEST_AUDIENCE, "exp": now + 3600},
        _ED_PRIVATE_KEY,
        algorithm="EdDSA",
        headers={"kid": "test-key-scrum104"},
    )


def _human_hdrs(idem: str) -> dict:
    return {"Authorization": f"Bearer {_make_human_jwt()}", "Idempotency-Key": idem}


def _agent_hdrs(token: str, idem: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": idem}


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM events WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM acceptance_criteria WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM users  WHERE email LIKE 'agent.{_PREFIX}-%'")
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
    name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents",
        json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert resp.status_code == 201, resp.text
    yield resp.json()["token"]
    _db_cleanup()


async def _create_ticket(client, agent_token: str, ticket_id: str) -> None:
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": f"Ticket {ticket_id}", "files_touched": []},
        headers=_agent_hdrs(agent_token, f"idem-create-{ticket_id}"),
    )
    assert resp.status_code == 201, resp.text


async def _bring_to_blocked(client, agent_token: str, ticket_id: str) -> None:
    await _create_ticket(client, agent_token, ticket_id)
    r = await client.post(f"/tickets/{ticket_id}/claim", headers=_agent_hdrs(agent_token, f"idem-claim-{ticket_id}"))
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/tickets/{ticket_id}/submit_review",
        json={"commit_sha": "deadbeef" * 5},
        headers=_agent_hdrs(agent_token, f"idem-submit-{ticket_id}"),
    )
    assert r.status_code == 200, r.text
    r = await client.post(
        f"/tickets/{ticket_id}/transition",
        json={"status": "blocked"},
        headers=_agent_hdrs(agent_token, f"idem-block-{ticket_id}"),
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "blocked"


async def test_human_can_unblock_and_cancel_with_events(client, agent_token, monkeypatch):
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    _JWKS_CACHE.clear()

    # --- blocked -> todo (unblock) ---
    blocked_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    await _bring_to_blocked(client, agent_token, blocked_id)

    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))
        r = await client.post(
            f"/tickets/{blocked_id}/transition",
            json={"status": "todo"},
            headers=_human_hdrs(f"idem-unblock-{blocked_id}"),
        )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "todo"

    events_resp = await client.get(f"/tickets/{blocked_id}/events", headers=_agent_hdrs(agent_token, "idem-noop"))
    assert events_resp.status_code == 200
    unblock_events = [e for e in events_resp.json() if e["type"] == "ticket.transitioned" and e["payload"]["new_status"] == "todo"]
    assert unblock_events, "No se escribió un Event para el desbloqueo"
    assert unblock_events[-1]["actor_id"] == _HUMAN_SUB

    # --- todo -> cancelled ---
    todo_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, agent_token, todo_id)

    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))
        r = await client.post(
            f"/tickets/{todo_id}/transition",
            json={"status": "cancelled"},
            headers=_human_hdrs(f"idem-cancel-{todo_id}"),
        )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"

    events_resp = await client.get(f"/tickets/{todo_id}/events", headers=_agent_hdrs(agent_token, "idem-noop2"))
    cancel_events = [e for e in events_resp.json() if e["type"] == "ticket.transitioned" and e["payload"]["new_status"] == "cancelled"]
    assert cancel_events, "No se escribió un Event para la cancelación"
    assert cancel_events[-1]["actor_id"] == _HUMAN_SUB

    # --- in_progress -> cancelled ---
    inprog_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, agent_token, inprog_id)
    r = await client.post(f"/tickets/{inprog_id}/claim", headers=_agent_hdrs(agent_token, f"idem-claim-{inprog_id}"))
    assert r.status_code == 200, r.text

    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))
        r = await client.post(
            f"/tickets/{inprog_id}/transition",
            json={"status": "cancelled"},
            headers=_human_hdrs(f"idem-cancel2-{inprog_id}"),
        )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"


async def test_human_cannot_reach_done_bypassing_verify(client, agent_token, monkeypatch):
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    _JWKS_CACHE.clear()

    ticket_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, agent_token, ticket_id)
    r = await client.post(f"/tickets/{ticket_id}/claim", headers=_agent_hdrs(agent_token, f"idem-claim-{ticket_id}"))
    assert r.status_code == 200, r.text

    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))

        # /transition never allows "done" as a target, for anyone.
        r_transition = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"status": "done"},
            headers=_human_hdrs(f"idem-human-done-{ticket_id}"),
        )
        assert r_transition.status_code in (403, 422), (
            f"Un humano no debe poder alcanzar 'done' via /transition (got {r_transition.status_code})"
        )
        assert r_transition.json().get("status") != "done" if r_transition.status_code == 200 else True

        # /complete requires an integer agent.id — a human (string sub) must be rejected.
        r_complete = await client.post(
            f"/tickets/{ticket_id}/complete",
            headers=_human_hdrs(f"idem-human-complete-{ticket_id}"),
        )
        assert r_complete.status_code in (403, 422), (
            f"Un humano no debe poder llamar /complete (got {r_complete.status_code})"
        )

        # /verify requires an integer agent.id AND role_scrum == 'reviewer' — rejected too.
        r_verify = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers=_human_hdrs(f"idem-human-verify-{ticket_id}"),
        )
        assert r_verify.status_code in (403, 422), (
            f"Un humano no debe poder llamar /verify (got {r_verify.status_code})"
        )

    final = await client.get(f"/tickets/{ticket_id}", headers=_agent_hdrs(agent_token, "idem-noop3"))
    assert final.json()["status"] != "done"
