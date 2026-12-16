"""
SCRUM-075 — Red tests for /verify + /complete review gate.

These tests MUST FAIL with the current implementation:
  1. test_verify_endpoint_exists         → /verify not registered (404)
  2. test_complete_endpoint_exists       → full happy-path fails at /verify (404)
  3. test_verify_requires_reviewer_role  → /verify not registered → 404, not 403
  4. test_complete_requires_approved_state → /complete from in_review returns 200, not 422
"""

import subprocess
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "tkt-rg-"


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute(f"DELETE FROM acceptance_criteria WHERE ticket_id LIKE '{_PREFIX}%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_PREFIX}%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_PREFIX}%'")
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
    result = []
    roles = ["dev", "reviewer"]
    for role in roles:
        name = f"{_PREFIX}{role}-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": role, "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201, f"Failed to create {role} agent: {resp.text}"
        result.append(resp.json()["token"])
    yield result  # [dev_token, reviewer_token]
    _db_cleanup()


def _hdrs(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_ticket(client, token: str, ticket_id: str) -> dict:
    resp = await client.post(
        "/tickets",
        json={"id": ticket_id, "type": "story", "title": f"RG test {ticket_id}"},
        headers={**_hdrs(token), "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201, f"ticket creation failed: {resp.text}"
    return resp.json()


async def _move_to_in_review(client, dev_token: str, ticket_id: str) -> None:
    r = await client.post(f"/tickets/{ticket_id}/claim", headers={**_hdrs(dev_token), "Idempotency-Key": f"idem-claim-{ticket_id}"})
    assert r.status_code == 200, f"claim failed: {r.text}"
    r = await client.post(
        f"/tickets/{ticket_id}/submit_review",
        json={"commit_sha": "deadbeef01234567890123456789012345678901"},
        headers={**_hdrs(dev_token), "Idempotency-Key": f"idem-submit-{ticket_id}"},
    )
    assert r.status_code == 200, f"submit_review failed: {r.text}"


def _git_repo(path, filename: str, content: str) -> str:
    """Crear un repo git real y descartable en *path* con un archivo; devuelve su HEAD.

    SCRUM-082: /verify exige `git rev-parse HEAD` == `ticket.commit_sha` y worktree
    limpio, así que un worktree de test ya no puede ser un directorio sin `.git`.
    """
    path.mkdir(parents=True, exist_ok=True)
    def run(*args):
        return subprocess.run(["git", *args], cwd=str(path), capture_output=True, text=True, check=True)
    run("init", "-q")
    run("config", "user.email", "test@example.com")
    run("config", "user.name", "test")
    (path / filename).write_text(content)
    run("add", "-A")
    run("commit", "-q", "-m", "initial")
    return run("rev-parse", "HEAD").stdout.strip()


# ---------------------------------------------------------------------------
# 1. /verify endpoint must exist (currently returns 404 — route not registered)
# ---------------------------------------------------------------------------
async def test_verify_endpoint_exists(client, tokens):
    dev_token, _reviewer_token = tokens
    tid = f"{_PREFIX}{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, dev_token, tid)
    await _move_to_in_review(client, dev_token, tid)

    r = await client.post(f"/tickets/{tid}/verify", headers={**_hdrs(_reviewer_token), "Idempotency-Key": f"idem-verify-{tid}"})
    assert r.status_code != 404, (
        "/verify endpoint not registered — got 404. "
        "Feature SCRUM-075 not implemented yet."
    )


# ---------------------------------------------------------------------------
# 2. Full happy-path: in_review → verify → approved → complete → done
#    (fails today because /verify doesn't exist)
# ---------------------------------------------------------------------------
async def test_complete_endpoint_exists(client, tokens, tmp_path, monkeypatch):
    dev_token, reviewer_token = tokens
    tid = f"{_PREFIX}{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, dev_token, tid)

    # /verify resuelve el worktree del ticket (SCRUM-075), exige al menos un
    # criterio (SCRUM-091) y, desde SCRUM-082, exige HEAD == commit_sha y sin
    # cambios sueltos: no usamos _move_to_in_review (commit_sha fake) porque
    # ahora el worktree tiene que ser un repo git real con ese mismo commit.
    worktree = tmp_path / tid
    commit_sha = _git_repo(worktree, "test_ok.py", "def test_ok():\n    assert True\n")
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, 'criterio de humo', 'pytest', 'test_ok.py')",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    r = await client.post(f"/tickets/{tid}/claim", headers={**_hdrs(dev_token), "Idempotency-Key": f"idem-claim-{tid}"})
    assert r.status_code == 200, f"claim failed: {r.text}"
    r = await client.post(
        f"/tickets/{tid}/submit_review",
        json={"commit_sha": commit_sha},
        headers={**_hdrs(dev_token), "Idempotency-Key": f"idem-submit-{tid}"},
    )
    assert r.status_code == 200, f"submit_review failed: {r.text}"

    # /verify must set ticket to 'approved'
    r_verify = await client.post(f"/tickets/{tid}/verify", headers={**_hdrs(reviewer_token), "Idempotency-Key": f"idem-verify-{tid}"})
    assert r_verify.status_code in (200, 201), (
        f"/verify endpoint missing or broken: {r_verify.status_code} {r_verify.text}"
    )
    assert r_verify.json().get("status") == "approved", (
        f"/verify should set status='approved', got: {r_verify.json().get('status')}"
    )

    # /complete must succeed from 'approved' state
    r_complete = await client.post(f"/tickets/{tid}/complete", headers={**_hdrs(reviewer_token), "Idempotency-Key": f"idem-complete-{tid}"})
    assert r_complete.status_code in (200, 201), (
        f"/complete from approved state failed: {r_complete.status_code} {r_complete.text}"
    )
    assert r_complete.json().get("status") == "done", (
        f"expected status='done' after complete, got: {r_complete.json().get('status')}"
    )


# ---------------------------------------------------------------------------
# 3. /verify requires reviewer role — non-reviewer must get 403
#    (fails today: /verify doesn't exist → returns 404, not 403)
# ---------------------------------------------------------------------------
async def test_verify_requires_reviewer_role(client, tokens):
    dev_token, _reviewer_token = tokens
    tid = f"{_PREFIX}{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, dev_token, tid)
    await _move_to_in_review(client, dev_token, tid)

    # dev agent (non-reviewer) calls /verify
    r = await client.post(f"/tickets/{tid}/verify", headers={**_hdrs(dev_token), "Idempotency-Key": f"idem-verify-{tid}-dev"})
    assert r.status_code == 403, (
        f"expected 403 for non-reviewer calling /verify, got {r.status_code}. "
        f"Feature SCRUM-075 role check not implemented."
    )


# ---------------------------------------------------------------------------
# 4. /complete requires ticket in 'approved' state — in_review → 422
#    (fails today: complete works from in_review → returns 200, not 422)
# ---------------------------------------------------------------------------
async def test_complete_requires_approved_state(client, tokens):
    dev_token, reviewer_token = tokens
    tid = f"{_PREFIX}{uuid.uuid4().hex[:8]}"
    await _create_ticket(client, dev_token, tid)
    await _move_to_in_review(client, dev_token, tid)

    # Try to complete without going through /verify (ticket is in_review, not approved)
    r = await client.post(f"/tickets/{tid}/complete", headers={**_hdrs(reviewer_token), "Idempotency-Key": f"idem-complete-{tid}"})
    assert r.status_code == 422, (
        f"expected 422 when completing a ticket not in 'approved' state, "
        f"got {r.status_code}. Review gate not enforced."
    )
