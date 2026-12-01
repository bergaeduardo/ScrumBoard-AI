"""
SCRUM-072 — Human authentication end-to-end gap.

These tests are intentionally written to FAIL with the current code and must
pass once SCRUM-072 is fixed.

Findings under test:
  1. `auth.py`'s require_auth does not handle human JWTs — it only does
     agent Bearer token (SHA-256 hash lookup in DB). jwks_auth.py is never
     called from the production middleware.
  2. No guard prevents SKIP_AUTH=true when APP_ENV=production.
"""
import base64
import hashlib
import hmac
import json
import secrets

from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, MagicMock

from app.adapters.db import get_db

# IMPORTANT: import from auth.py (the production middleware), NOT jwks_auth.py.
# jwks_auth.py handles JWTs correctly but is NOT wired into the main app.
from app.http.middleware.auth import require_auth as prod_require_auth

TEST_SECRET = "test-human-auth-secret-scrum072"

# ---------------------------------------------------------------------------
# Minimal FastAPI app wired to the PRODUCTION auth middleware (auth.py)
# ---------------------------------------------------------------------------

_test_app = FastAPI()


@_test_app.get("/probe")
async def _probe(_=Depends(prod_require_auth)):
    return {"ok": True}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hs256_jwt(user_id: str, secret: str) -> str:
    """Build a minimal valid HS256 JWT compatible with Better Auth."""
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    payload_b64 = base64.urlsafe_b64encode(
        json.dumps({"sub": user_id}).encode()
    ).rstrip(b"=").decode()
    signing_input = f"{header}.{payload_b64}".encode()
    sig = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{header}.{payload_b64}.{sig_b64}"


# ---------------------------------------------------------------------------
# test_accepts_agent_or_human_jwt
#
# SCRUM-072: require_auth (auth.py) only handles agent tokens.
# A human JWT is treated as an opaque string, hashed, and looked up in
# the agents table — it's never found → 401.
# ---------------------------------------------------------------------------

async def test_accepts_agent_or_human_jwt(monkeypatch):
    """
    require_auth (auth.py) must accept both agent Bearer tokens and human JWTs.

    TODAY FAILS: auth.py hashes the JWT string and finds no matching agent in
    DB → 401.  jwks_auth.py (which handles JWTs correctly) is never called.

    Will PASS once the fix bridges auth.py → jwks_auth.py for JWT-shaped tokens.
    """
    monkeypatch.setenv("BETTER_AUTH_SECRET", TEST_SECRET)
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    raw_agent_token = secrets.token_hex(32)
    mock_agent = MagicMock()
    mock_agent.id = 999
    mock_agent.name = "qa-agent-scrum072"

    # --- Part 1: agent Bearer token must be accepted (passes today) ---
    async def _mock_db_agent():
        mock = AsyncMock()
        mock.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=mock_agent)
        )
        yield mock

    _test_app.dependency_overrides[get_db] = _mock_db_agent
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {raw_agent_token}"})
        assert resp.status_code == 200, (
            f"Agent Bearer token should be accepted by require_auth, got {resp.status_code}"
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)

    # --- Part 2: human HS256 JWT must be accepted (FAILS today) ---
    async def _mock_db_no_agent():
        # DB returns no agent — simulates the JWT path where no agent row exists.
        mock = AsyncMock()
        mock.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        )
        yield mock

    _test_app.dependency_overrides[get_db] = _mock_db_no_agent
    try:
        human_jwt = _make_hs256_jwt("human-user-072", TEST_SECRET)
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {human_jwt}"})
        # SCRUM-072: auth.py hashes the JWT string, finds no agent → 401.
        # This assertion FAILS today, demonstrating the bug.
        assert resp.status_code == 200, (
            f"Human JWT must be accepted by require_auth (auth.py), got {resp.status_code}. "
            "SCRUM-072: auth.py never delegates to jwks_auth.py for JWT verification."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# test_skip_auth_refused_in_production
#
# SCRUM-072: no guard prevents SKIP_AUTH=true in production.
# ---------------------------------------------------------------------------

async def test_skip_auth_refused_in_production(monkeypatch):
    """
    When APP_ENV=production, SKIP_AUTH=true must be refused.

    TODAY FAILS: auth.py short-circuits to _DevAgent() whenever SKIP_AUTH=true,
    regardless of APP_ENV.  A protected endpoint returns 200 instead of the
    expected 401 (or 500 if the guard fires at startup).

    Will PASS once a production guard is added to auth.py or main.py.
    """
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SKIP_AUTH", "true")

    # Use mock DB so the test isolates the production guard check in require_auth,
    # not a DB-connection failure that is unrelated to the finding.
    async def _mock_db_no_agent():
        mock = AsyncMock()
        mock.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        )
        yield mock

    _test_app.dependency_overrides[get_db] = _mock_db_no_agent
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe")
    finally:
        _test_app.dependency_overrides.pop(get_db, None)

    # Must be 401 (auth refused) or 500 (startup guard triggered).
    # Currently 200 because SKIP_AUTH bypasses require_auth unconditionally.
    assert resp.status_code in (401, 500), (
        f"APP_ENV=production + SKIP_AUTH=true must be refused (expected 401 or 500), "
        f"got {resp.status_code}. "
        "SCRUM-072: auth.py has no production guard against SKIP_AUTH."
    )
