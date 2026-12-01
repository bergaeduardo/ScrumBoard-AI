import base64
import hashlib
import hmac
import json
import os
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _b64url_decode(s: str) -> bytes:
    rem = len(s) % 4
    if rem:
        s += "=" * (4 - rem)
    return base64.urlsafe_b64decode(s)


def _verify_hs256_jwt(token: str, secret: str) -> dict:
    """Verify an HS256 JWT using HMAC-SHA256. Returns payload dict or raises ValueError."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("not a JWT")
    h, p, sig = parts
    signing_input = f"{h}.{p}".encode()
    expected = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    actual = _b64url_decode(sig)
    if not hmac.compare_digest(expected, actual):
        raise ValueError("bad signature")
    return json.loads(_b64url_decode(p))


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
    if os.environ.get("APP_ENV") == "production" and os.environ.get("SKIP_AUTH", "").lower() == "true":
        raise HTTPException(status_code=500, detail="SKIP_AUTH=true is not allowed in production (APP_ENV=production)")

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

    # Fallback: verify as a human JWT (HS256 via Better Auth secret)
    if raw_token.count(".") == 2:
        secret = os.environ.get("BETTER_AUTH_SECRET", "")
        try:
            payload = _verify_hs256_jwt(raw_token, secret)
            return _HumanUser(payload.get("sub", ""))  # type: ignore[return-value]
        except ValueError:
            pass

    raise HTTPException(status_code=401, detail="Invalid token")


async def require_admin_auth(agent: Agent = Depends(require_auth)) -> Agent:
    if not getattr(agent, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return agent
