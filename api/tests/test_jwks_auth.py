import base64
import hashlib
import hmac
import json
import os
import pathlib
import psycopg2
import secrets
import pytest
import pytest_asyncio
from fastapi import FastAPI, Depends, Request
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, MagicMock

from app.adapters.db import DATABASE_URL, get_db
from app.http.middleware.jwks_auth import require_auth as jwks_require_auth

TEST_SECRET = "test-jwks-secret-for-pytest-scrum013"
_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")

# --- Minimal FastAPI test app that uses the jwks_auth middleware ---
_app = FastAPI()


@_app.get("/protected")
async def _protected_route(request: Request, _=Depends(jwks_require_auth)):
    return {"actor_id": request.state.actor_id, "actor_type": request.state.actor_type}


# --- Helpers ---

def _make_jwt(user_id: str, secret: str) -> str:
    """Build a minimal valid HS256 JWT."""
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": user_id}).encode()
    ).rstrip(b"=").decode()
    signing_input = f"{header}.{payload}".encode()
    sig = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{header}.{payload}.{sig_b64}"


async def _mock_db():
    """Mock DB session that returns no agent (for JWT-only tests)."""
    mock = AsyncMock()
    mock.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    yield mock


def _create_agent_sync(name: str) -> str:
    """Insert a test agent and return the raw (un-hashed) token."""
    raw_token = secrets.token_hex(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (email, kind) VALUES (%s, 'agent') RETURNING id",
                (f"agent.{name}@scrumboard.local",),
            )
            user_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO agents (user_id, name, role_scrum, token_hash, max_budget_usd)"
                " VALUES (%s, %s, 'dev', %s, 1.0)",
                (user_id, name, token_hash),
            )
        conn.commit()
    finally:
        conn.close()
    return raw_token


def _cleanup_agent_sync(name: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name = %s", (name,))
            cur.execute("DELETE FROM users WHERE email = %s", (f"agent.{name}@scrumboard.local",))
        conn.commit()
    finally:
        conn.close()


# --- Fixtures ---

@pytest_asyncio.fixture
async def jwt_client(monkeypatch):
    monkeypatch.setenv("BETTER_AUTH_SECRET", TEST_SECRET)
    _app.dependency_overrides[get_db] = _mock_db
    async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as c:
        yield c
    _app.dependency_overrides.pop(get_db, None)


# --- Tests ---

async def test_session_authenticated_and_unauthenticated(jwt_client):
    """Protected route returns 200 when authenticated with JWT, 401 when not."""
    # Authenticated: valid human JWT
    token = _make_jwt("user-session-42", TEST_SECRET)
    resp = await jwt_client.get("/protected", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["actor_id"] == "user-session-42"
    assert data["actor_type"] == "human"

    # Unauthenticated: no Authorization header
    resp_unauth = await jwt_client.get("/protected")
    assert resp_unauth.status_code == 401


async def test_fastapi_validates_human_jwt(jwt_client):
    """FastAPI extracts user_id from JWT sub claim and sets actor_type=human."""
    token = _make_jwt("human-user-99", TEST_SECRET)
    resp = await jwt_client.get("/protected", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["actor_id"] == "human-user-99"
    assert data["actor_type"] == "human"


async def test_human_and_agent_tokens_coexist():
    """Both human JWT and agent Bearer tokens grant access to the same protected route."""
    name = "jwks-coexist-agent"
    _cleanup_agent_sync(name)
    agent_raw_token = _create_agent_sync(name)

    prev_secret = os.environ.get("BETTER_AUTH_SECRET")
    os.environ["BETTER_AUTH_SECRET"] = TEST_SECRET
    try:
        # 1. Agent token — real DB, no override
        _app.dependency_overrides.pop(get_db, None)
        async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as c:
            resp_agent = await c.get(
                "/protected",
                headers={"Authorization": f"Bearer {agent_raw_token}"},
            )
        assert resp_agent.status_code == 200
        assert resp_agent.json()["actor_type"] == "agent"

        # 2. Human JWT — mock DB (no DB hit for JWT path)
        _app.dependency_overrides[get_db] = _mock_db
        try:
            jwt = _make_jwt("human-coexist-1", TEST_SECRET)
            async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as c:
                resp_human = await c.get(
                    "/protected",
                    headers={"Authorization": f"Bearer {jwt}"},
                )
        finally:
            _app.dependency_overrides.pop(get_db, None)

        assert resp_human.status_code == 200
        assert resp_human.json()["actor_type"] == "human"
    finally:
        if prev_secret is None:
            os.environ.pop("BETTER_AUTH_SECRET", None)
        else:
            os.environ["BETTER_AUTH_SECRET"] = prev_secret
        _cleanup_agent_sync(name)


def test_login_page_renders():
    """Login page component has an email input and a password input."""
    page = (
        pathlib.Path(__file__).parent.parent.parent
        / "frontend"
        / "src"
        / "app"
        / "login"
        / "page.tsx"
    )
    assert page.exists(), f"login page not found at {page}"
    content = page.read_text(encoding="utf-8")
    assert 'type="email"' in content, "missing email input"
    assert 'type="password"' in content, "missing password input"
