import hashlib
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)) -> Agent:
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    raw_token = auth_header[len("Bearer "):]
    result = await db.execute(select(Agent).where(Agent.token_hash == hash_token(raw_token)))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return agent
