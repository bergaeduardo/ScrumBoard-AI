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


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)):
    """Accept agent Bearer token (hash-based) or human JWT (HS256 via BETTER_AUTH_SECRET)."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_token = auth_header[7:]

    # Human JWT: 3 base64url segments separated by dots
    if raw_token.count(".") == 2:
        secret = os.getenv("BETTER_AUTH_SECRET", "")
        try:
            payload = _verify_hs256_jwt(raw_token, secret)
            request.state.actor_id = payload.get("sub", "")
            request.state.actor_type = "human"
            return request.state
        except ValueError:
            raise HTTPException(status_code=401, detail="Invalid JWT")

    # Agent Bearer token: SHA-256 hash lookup in DB
    result = await db.execute(select(Agent).where(Agent.token_hash == _hash_token(raw_token)))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    request.state.actor_id = str(agent.id)
    request.state.actor_type = "agent"
    return agent
