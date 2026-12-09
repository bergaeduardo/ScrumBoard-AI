import base64
import hashlib
import os
import time

import httpx
import jwt as pyjwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent

_JWKS_CACHE: dict = {}  # kid -> (Ed25519PublicKey | None, cached_at); None = negative (key not found)
_JWKS_TTL = 300  # 5 minutes for positive cache entries
_JWKS_NEG_TTL = 60  # 1 minute for negative cache entries (unknown kid)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _b64url_decode(s: str) -> bytes:
    rem = len(s) % 4
    if rem:
        s += "=" * (4 - rem)
    return base64.urlsafe_b64decode(s)


async def _get_jwks_public_key(kid: str) -> Ed25519PublicKey:
    now = time.monotonic()
    if kid in _JWKS_CACHE:
        key, cached_at = _JWKS_CACHE[kid]
        if key is None:
            # Negative cache hit: unknown kid — skip download if TTL not expired
            if now - cached_at < _JWKS_NEG_TTL:
                raise ValueError(f"Key {kid!r} not found in JWKS (cached negative)")
            del _JWKS_CACHE[kid]
        elif now - cached_at < _JWKS_TTL:
            return key

    jwks_url = os.environ.get("JWKS_URL", "")
    if not jwks_url:
        raise ValueError("JWKS_URL not configured")

    async with httpx.AsyncClient() as client:
        resp = await client.get(jwks_url)
        resp.raise_for_status()
        jwks = resp.json()

    for jwk in jwks.get("keys", []):
        if (
            jwk.get("kid") == kid
            and jwk.get("kty") == "OKP"
            and jwk.get("crv") == "Ed25519"
        ):
            raw = _b64url_decode(jwk["x"])
            pub_key = Ed25519PublicKey.from_public_bytes(raw)
            _JWKS_CACHE[kid] = (pub_key, now)
            return pub_key

    # Cache the negative result to avoid repeated JWKS downloads for the same unknown kid
    _JWKS_CACHE[kid] = (None, now)
    raise ValueError(f"Key {kid!r} not found in JWKS")


async def _verify_eddsa_jwt(token: str) -> dict:
    """Verify an EdDSA JWT via JWKS. Returns payload dict or raises ValueError."""
    if token.count(".") != 2:
        raise ValueError("not a JWT")

    try:
        header = pyjwt.get_unverified_header(token)
    except Exception as exc:
        raise ValueError(f"invalid JWT header: {exc}") from exc

    alg = header.get("alg", "")
    if alg != "EdDSA":
        raise ValueError(f"unsupported algorithm: {alg!r} — only EdDSA accepted")

    kid = header.get("kid", "")
    if not kid:
        raise ValueError("missing kid in JWT header")

    pub_key = await _get_jwks_public_key(kid)

    issuer = os.environ.get("BETTER_AUTH_ISSUER") or None
    audience = os.environ.get("BETTER_AUTH_AUDIENCE") or None

    decode_options: dict = {"verify_exp": True}
    if not issuer:
        decode_options["verify_iss"] = False
    if not audience:
        decode_options["verify_aud"] = False

    try:
        payload = pyjwt.decode(
            token,
            pub_key,
            algorithms=["EdDSA"],
            issuer=issuer,
            audience=audience,
            options=decode_options,
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise ValueError("token expired") from exc
    except pyjwt.InvalidAudienceError as exc:
        raise ValueError("invalid audience") from exc
    except pyjwt.InvalidIssuerError as exc:
        raise ValueError("invalid issuer") from exc
    except pyjwt.PyJWTError as exc:
        raise ValueError(f"JWT verification failed: {exc}") from exc

    return payload


class _DevAgent:
    """Minimal Agent stand-in used when SKIP_AUTH=true."""
    id = None
    name = "dev-user"
    token_hash = ""
    capabilities = []
    is_admin = True


class _HumanUser:
    """Stand-in for authenticated human users (JWT path)."""
    is_admin = False

    def __init__(self, sub: str):
        self.id = sub
        self.name = sub
        self.token_hash = ""
        self.capabilities = []


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)) -> Agent:
    if os.environ.get("SKIP_AUTH", "").lower() == "true":
        return _DevAgent()  # type: ignore[return-value]

    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_token = auth_header[len("Bearer "):]

    result = await db.execute(select(Agent).where(Agent.token_hash == hash_token(raw_token)))
    agent = result.scalar_one_or_none()
    if agent is not None:
        return agent

    # Fallback: verify as a human JWT (EdDSA via JWKS per ADR-001)
    if raw_token.count(".") == 2:
        try:
            payload = await _verify_eddsa_jwt(raw_token)
            return _HumanUser(payload.get("sub", ""))  # type: ignore[return-value]
        except ValueError:
            pass

    raise HTTPException(status_code=401, detail="Invalid token")


async def require_admin_auth(agent: Agent = Depends(require_auth)) -> Agent:
    if not getattr(agent, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return agent
