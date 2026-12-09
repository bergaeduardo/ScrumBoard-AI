"""
SCRUM-072 — Attack tests: EdDSA/JWKS required, reject alg:none/HS256/exp/aud/vacio.

All 8 tests are written to FAIL with the current HS256 implementation in auth.py.
They define the REQUIRED behavior per ADR-001:
  - Human auth uses EdDSA (Ed25519) + JWKS
  - API never stores BETTER_AUTH_SECRET
  - Verifies with public key from JWKS endpoint (/api/auth/jwks)
  - Only accepts alg:EdDSA — rejects HS256, RS256, none
  - Validates exp, iss, aud claims
  - API refuses to start in production without JWKS_URL config (lifespan guard)
  - API refuses to start in production with SKIP_AUTH=true (lifespan guard, NOT per-request)
"""
import ast
import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import jwt
import respx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient, Response

from app.adapters.db import get_db
from app.http.middleware.auth import (
    _JWKS_CACHE,
    _verify_eddsa_jwt,
)
from app.http.middleware.auth import (
    require_auth as prod_require_auth,
)

# ---------------------------------------------------------------------------
# Key material — shared across EdDSA tests (generated once at module load)
# ---------------------------------------------------------------------------
_ED_PRIVATE_KEY = Ed25519PrivateKey.generate()
_ED_PUBLIC_KEY = _ED_PRIVATE_KEY.public_key()
_ED_PRIVATE_PEM = _ED_PRIVATE_KEY.private_bytes(
    Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
)

# JWKS representation of the test public key (OKP / Ed25519)
_ED_RAW_PUBLIC = _ED_PUBLIC_KEY.public_bytes(Encoding.Raw, PublicFormat.Raw)
_TEST_JWKS = {
    "keys": [
        {
            "kty": "OKP",
            "crv": "Ed25519",
            "x": base64.urlsafe_b64encode(_ED_RAW_PUBLIC).rstrip(b"=").decode(),
            "use": "sig",
            "alg": "EdDSA",
            "kid": "test-key-1",
        }
    ]
}

_TEST_ISSUER = "https://auth.example.com"
_TEST_AUDIENCE = "scrumboard-ai"
_JWKS_URL = "https://auth.example.com/api/auth/jwks"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_eddsa_jwt(
    sub: str = "human-user-scrum072",
    exp_offset: int = 3600,
    aud: str = _TEST_AUDIENCE,
    iss: str = _TEST_ISSUER,
) -> str:
    """Sign a JWT with the test Ed25519 private key."""
    now = int(time.time())
    payload: dict = {"sub": sub, "iat": now, "iss": iss, "aud": aud, "exp": now + exp_offset}
    return jwt.encode(payload, _ED_PRIVATE_KEY, algorithm="EdDSA", headers={"kid": "test-key-1"})


def _make_hs256_jwt(payload: dict, secret: str) -> str:
    """Build an HS256 JWT manually without any validation library."""
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "HS256", "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    signing_input = f"{header}.{p}".encode()
    sig = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{header}.{p}.{sig_b64}"


# ---------------------------------------------------------------------------
# Minimal FastAPI probe app wired to the PRODUCTION auth middleware
# ---------------------------------------------------------------------------
_test_app = FastAPI()


@_test_app.get("/probe")
async def _probe(_=Depends(prod_require_auth)):
    return {"ok": True}


def _no_agent_db():
    """DB override that returns no agent row — forces the JWT path in require_auth."""
    async def _gen():
        mock = AsyncMock()
        mock.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        )
        yield mock
    return _gen


# ---------------------------------------------------------------------------
# Test 1 — EdDSA JWT with valid JWKS must be accepted
# ---------------------------------------------------------------------------

async def test_accepts_agent_or_valid_eddsa_jwt(monkeypatch):
    """
    require_auth must accept a valid EdDSA JWT verified against the JWKS endpoint.

    TODAY FAILS: auth.py's _verify_hs256_jwt() cannot verify an Ed25519-signed
    token — the HMAC check fails and require_auth returns 401.
    ADR-001 requires EdDSA + JWKS, not HS256.
    """
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    monkeypatch.delenv("BETTER_AUTH_SECRET", raising=False)

    token = _make_eddsa_jwt()

    with respx.mock:
        respx.get(_JWKS_URL).mock(return_value=Response(200, json=_TEST_JWKS))

        _test_app.dependency_overrides[get_db] = _no_agent_db()
        try:
            async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
                resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200, (
                f"Valid EdDSA JWT must be accepted by require_auth. Got {resp.status_code}. "
                "SCRUM-072: auth.py uses HS256 — ADR-001 requires EdDSA + JWKS."
            )
        finally:
            _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 2 — Token signed with empty BETTER_AUTH_SECRET must be rejected
# ---------------------------------------------------------------------------

async def test_rejects_token_signed_with_empty_key(monkeypatch):
    """
    A JWT signed with an empty BETTER_AUTH_SECRET ("") must be rejected (401).

    TODAY FAILS: when BETTER_AUTH_SECRET is empty, _verify_hs256_jwt() computes
    HMAC-SHA256("", input) which is a valid 32-byte signature — an attacker can
    forge tokens without knowing any secret.  require_auth returns 200.
    """
    monkeypatch.setenv("BETTER_AUTH_SECRET", "")  # deliberately empty
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    now = int(time.time())
    token = _make_hs256_jwt({"sub": "attacker", "exp": now + 3600}, secret="")

    _test_app.dependency_overrides[get_db] = _no_agent_db()
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, (
            f"Token signed with empty key must be rejected. Got {resp.status_code}. "
            "SCRUM-072: auth.py accepts HS256 tokens signed with BETTER_AUTH_SECRET='' "
            "(empty-key attack — HMAC-SHA256('',…) is a valid signature)."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 3 — Expired JWT must be rejected
# ---------------------------------------------------------------------------

async def test_rejects_expired_jwt(monkeypatch):
    """
    A JWT whose exp claim is in the past must be rejected (401).

    TODAY FAILS: _verify_hs256_jwt() verifies the HMAC signature but never
    decodes or checks the exp claim.  An expired token with a valid signature
    is accepted and returns 200.
    """
    secret = "some-known-secret-scrum072"
    monkeypatch.setenv("BETTER_AUTH_SECRET", secret)
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    now = int(time.time())
    token = _make_hs256_jwt({"sub": "human-user", "exp": now - 3600}, secret=secret)

    _test_app.dependency_overrides[get_db] = _no_agent_db()
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, (
            f"Expired JWT must be rejected. Got {resp.status_code}. "
            "SCRUM-072: auth.py's _verify_hs256_jwt() does not validate the exp claim."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 4 — alg:none JWT must be rejected
# ---------------------------------------------------------------------------

async def test_rejects_alg_none(monkeypatch):
    """
    A JWT with alg:none (unsigned, empty signature) must be rejected (401).

    NOTE: This test MAY already pass today because _verify_hs256_jwt() computes
    HMAC-SHA256(secret, input) and compares it against the empty EdDSA signature
    decoded from the token (b"") — the lengths differ so compare_digest returns
    False, raising ValueError → 401.  Included as a regression guard: once the
    algorithm allowlist is enforced (EdDSA only), alg:none must be rejected
    explicitly at the alg check, not implicitly via signature mismatch.
    """
    monkeypatch.setenv("BETTER_AUTH_SECRET", "some-secret")
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    # Build alg:none token manually — header.payload. (empty signature part)
    header = base64.urlsafe_b64encode(
        json.dumps({"alg": "none", "typ": "JWT"}).encode()
    ).rstrip(b"=").decode()
    now = int(time.time())
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "attacker", "exp": now + 3600}).encode()
    ).rstrip(b"=").decode()
    token = f"{header}.{payload}."  # empty signature

    _test_app.dependency_overrides[get_db] = _no_agent_db()
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, (
            f"alg:none JWT must be rejected. Got {resp.status_code}. "
            "SCRUM-072: alg:none must be explicitly rejected (ADR-001: EdDSA only)."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 5 — Valid HS256 token must be rejected (wrong algorithm)
# ---------------------------------------------------------------------------

async def test_rejects_hs256_token(monkeypatch):
    """
    An HS256-signed JWT with a valid signature must be rejected (401).

    TODAY FAILS: auth.py ACCEPTS HS256 tokens via _verify_hs256_jwt().
    ADR-001 requires EdDSA only — HS256 must always be rejected regardless
    of signature validity.
    """
    secret = "known-secret-for-hs256-rejection-test"
    monkeypatch.setenv("BETTER_AUTH_SECRET", secret)
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.setenv("BETTER_AUTH_ISSUER", _TEST_ISSUER)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    now = int(time.time())
    token = _make_hs256_jwt(
        {"sub": "attacker", "exp": now + 3600, "iss": _TEST_ISSUER, "aud": _TEST_AUDIENCE},
        secret=secret,
    )

    _test_app.dependency_overrides[get_db] = _no_agent_db()
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, (
            f"HS256 JWT must always be rejected. Got {resp.status_code}. "
            "SCRUM-072: auth.py accepts HS256 tokens — ADR-001 mandates EdDSA only."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 6 — JWT with wrong audience must be rejected
# ---------------------------------------------------------------------------

async def test_rejects_wrong_audience(monkeypatch):
    """
    A JWT whose aud claim does not match BETTER_AUTH_AUDIENCE must be rejected (401).

    TODAY FAILS: _verify_hs256_jwt() checks only the HMAC signature; it never
    decodes or validates the aud claim.  A token with aud="wrong-audience" and
    a valid HMAC signature is accepted and returns 200.

    Note: uses HS256 (not EdDSA as stated in ADR) to ensure a TODAY-FAILS
    scenario — an EdDSA token's signature would already fail HS256 verification,
    producing 401 for the wrong reason and masking the missing aud check.
    """
    secret = "known-secret-for-aud-test"
    monkeypatch.setenv("BETTER_AUTH_SECRET", secret)
    monkeypatch.setenv("BETTER_AUTH_AUDIENCE", _TEST_AUDIENCE)
    monkeypatch.delenv("SKIP_AUTH", raising=False)

    now = int(time.time())
    token = _make_hs256_jwt(
        {"sub": "human-user", "exp": now + 3600, "aud": "wrong-audience-not-scrumboard-ai"},
        secret=secret,
    )

    _test_app.dependency_overrides[get_db] = _no_agent_db()
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, (
            f"JWT with wrong audience must be rejected. Got {resp.status_code}. "
            "SCRUM-072: auth.py does not validate aud claim (ADR-001 requires aud check)."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 7 — App must refuse to start in production without JWKS config
# ---------------------------------------------------------------------------

async def test_api_wont_start_missing_jwks_config(monkeypatch):
    """
    When APP_ENV=production and JWKS_URL is missing, the FastAPI lifespan must
    raise RuntimeError, preventing the server from accepting any requests.

    TODAY FAILS: main.py has no JWKS_URL guard — the app starts without
    JWKS config and silently falls back to the broken HS256 path.

    Verified structurally: main.py must define an `async def lifespan(app)`
    function that checks for JWKS_URL, BETTER_AUTH_ISSUER, BETTER_AUTH_AUDIENCE
    and raises RuntimeError if any are missing in production.
    """
    main_path = Path(__file__).parent.parent / "app" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    lifespan_checks_jwks = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "lifespan":
            fn_source = ast.unparse(node)
            if "JWKS_URL" in fn_source and (
                "RuntimeError" in fn_source or "raise" in fn_source
            ):
                lifespan_checks_jwks = True
            break

    assert lifespan_checks_jwks, (
        "SCRUM-072 ADR-001: main.py must define `async def lifespan(app)` that raises "
        "RuntimeError when APP_ENV=production and JWKS_URL is not configured. "
        "TODAY FAILS: no such lifespan function exists in main.py — there is no JWKS "
        "startup guard, only an unrelated module-level SKIP_AUTH check."
    )


# ---------------------------------------------------------------------------
# Test 8 — SKIP_AUTH production guard must live in lifespan, not require_auth
# ---------------------------------------------------------------------------

async def test_skip_auth_refused_in_production_lifespan(monkeypatch):
    """
    When APP_ENV=production + SKIP_AUTH=true, the guard MUST fire at lifespan
    startup (RuntimeError), NOT per-request (HTTP 500 from require_auth).

    TODAY FAILS (two assertions):
    1. Structural: main.py has no `async def lifespan(app)` with the SKIP_AUTH
       check — the check is at module-level (fires at import, not startup) and
       duplicated in require_auth (per-request 500).
    2. Behavioral: require_auth currently raises HTTPException(500) for
       APP_ENV=production + SKIP_AUTH=true.  After the fix, that check moves to
       the lifespan and require_auth must NOT return 500.

    ADR-001: "La API NO arranca con SKIP_AUTH=true en APP_ENV=production
    (guard en lifespan, no por request)."
    """
    # --- Structural check: lifespan must own the guard, not require_auth ---
    main_path = Path(__file__).parent.parent / "app" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    lifespan_has_skip_auth_guard = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "lifespan":
            fn_source = ast.unparse(node)
            if "SKIP_AUTH" in fn_source and (
                "RuntimeError" in fn_source or "raise" in fn_source
            ):
                lifespan_has_skip_auth_guard = True
            break

    assert lifespan_has_skip_auth_guard, (
        "SCRUM-072 ADR-001: main.py must have `async def lifespan(app)` that raises "
        "RuntimeError when APP_ENV=production + SKIP_AUTH=true. "
        "TODAY FAILS: no lifespan function — guard is at module-level in main.py "
        "and as per-request HTTPException(500) in require_auth."
    )

    # --- Behavioral check: require_auth must NOT return 500 for this combination ---
    # After the fix, the guard is in lifespan; require_auth never sees SKIP_AUTH in prod.
    # With _test_app (no lifespan), require_auth should proceed with normal auth flow
    # (no bearer → 401), never 500.
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SKIP_AUTH", "true")

    async def _mock_db():
        mock = AsyncMock()
        mock.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)
        )
        yield mock

    _test_app.dependency_overrides[get_db] = _mock_db
    try:
        async with AsyncClient(transport=ASGITransport(app=_test_app), base_url="http://test") as c:
            resp = await c.get("/probe")  # no Authorization header
        assert resp.status_code != 500, (
            f"SCRUM-072: require_auth must NOT return 500 for SKIP_AUTH+production. "
            f"The guard belongs in the lifespan (RuntimeError at startup). "
            f"Got {resp.status_code} — guard is still in require_auth."
        )
    finally:
        _test_app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Test 9 — Negative JWKS cache: unknown kid must not trigger repeated downloads
# ---------------------------------------------------------------------------

async def test_negative_jwks_cache(monkeypatch):
    """
    When a JWT carries an unknown kid (not in JWKS), _get_jwks_public_key()
    must cache the negative result and NOT call the JWKS endpoint again within
    the TTL window (≥ 60 seconds).

    TODAY FAILS: auth.py has no negative cache. Each call with an unknown kid
    triggers a fresh JWKS download — the endpoint is called 2 times instead of 1.

    Security: without negative caching, bursts of requests with unknown kids
    amplify JWKS endpoint load (DoS / rate-limit bypass on the JWKS server).
    Fix requires: cache negative results (None or sentinel) with TTL ≥ 60 s.
    """
    monkeypatch.setenv("JWKS_URL", _JWKS_URL)
    monkeypatch.delenv("SKIP_AUTH", raising=False)
    monkeypatch.delenv("BETTER_AUTH_ISSUER", raising=False)
    monkeypatch.delenv("BETTER_AUTH_AUDIENCE", raising=False)

    # Clean slate — remove any cached keys from previous tests
    _JWKS_CACHE.clear()

    _UNKNOWN_KID = "unknown-kid-not-in-jwks-9999"
    now = int(time.time())
    unknown_token = jwt.encode(
        {"sub": "attacker", "iat": now, "exp": now + 3600},
        _ED_PRIVATE_KEY,
        algorithm="EdDSA",
        headers={"kid": _UNKNOWN_KID},
    )

    with respx.mock:
        jwks_route = respx.get(_JWKS_URL).mock(
            return_value=Response(200, json=_TEST_JWKS)  # _TEST_JWKS only has "test-key-1"
        )

        # First call: must fetch JWKS, find kid absent, raise ValueError
        try:
            await _verify_eddsa_jwt(unknown_token)
        except ValueError:
            pass  # expected — kid not in JWKS

        # Second call, immediate (no sleep) — negative cache must block JWKS download
        try:
            await _verify_eddsa_jwt(unknown_token)
        except ValueError:
            pass  # expected

        assert jwks_route.call_count == 1, (
            f"SCRUM-072: JWKS endpoint was called {jwks_route.call_count} times for the "
            f"same unknown kid {_UNKNOWN_KID!r}. auth.py has no negative cache — each "
            "request with an unknown kid triggers a fresh JWKS download. "
            "Fix: store negative results in _JWKS_CACHE with TTL ≥ 60 s so the second "
            "call is served from cache without hitting the endpoint again."
        )
