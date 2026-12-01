import hashlib
import os
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class _DevAgent:
    """Minimal Agent stand-in used when SKIP_AUTH=true."""
    id = None
    name = "dev-user"
    token_hash = ""
    capabilities = []
    is_admin = True


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)) -> Agent:
    if os.environ.get("SKIP_AUTH", "").lower() == "true":
        return _DevAgent()  # type: ignore[return-value]

    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_token = auth_header[len("Bearer "):]
    result = await db.execute(select(Agent).where(Agent.token_hash == hash_token(raw_token)))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return agent


async def require_admin_auth(agent: Agent = Depends(require_auth)) -> Agent:
    if not getattr(agent, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return agent
