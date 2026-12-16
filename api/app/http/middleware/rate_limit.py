import hashlib
import os
import time

import redis.asyncio as aioredis
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

WINDOW = int(os.environ.get("RATE_LIMIT_WINDOW", "60"))
MAX_REQUESTS = int(os.environ.get("RATE_LIMIT_MAX", "60"))
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

_redis_client: aioredis.Redis | None = None


def _get_redis_client() -> aioredis.Redis:
    """Lazily build and cache a single Redis client, reused across requests
    instead of opening (and closing) a new connection on every request."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    return _redis_client


def _identity_key(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[len("Bearer "):]
        return "rl:token:" + hashlib.sha256(token.encode()).hexdigest()[:16]
    client_host = request.client.host if request.client else "unknown"
    return "rl:ip:" + hashlib.sha256(client_host.encode()).hexdigest()[:16]


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        key = _identity_key(request)

        try:
            r = _get_redis_client()
            now = time.time()
            pipe = r.pipeline()
            pipe.zadd(key, {str(now): now})
            pipe.zremrangebyscore(key, 0, now - WINDOW)
            pipe.zcard(key)
            pipe.expire(key, WINDOW + 10)
            results = await pipe.execute()
            count = results[2]
            if count > MAX_REQUESTS:
                return JSONResponse(
                    {"detail": "rate limit exceeded"},
                    status_code=429,
                    headers={"Retry-After": str(WINDOW)},
                )
        except Exception:
            pass  # fail open

        return await call_next(request)
