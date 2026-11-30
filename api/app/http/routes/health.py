import os

import redis.asyncio as aioredis
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.adapters.db import AsyncSessionLocal

router = APIRouter()

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")


@router.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@router.get("/ready")
async def ready():
    result = {"db": "ok", "redis": "ok"}
    status = 200

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        result["db"] = "fail"
        status = 503

    try:
        r = aioredis.from_url(REDIS_URL, decode_responses=True)
        await r.ping()
        await r.aclose()
    except Exception:
        result["redis"] = "fail"
        status = 503

    return JSONResponse(result, status_code=status)
