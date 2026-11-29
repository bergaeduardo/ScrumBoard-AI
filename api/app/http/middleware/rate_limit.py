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


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return await call_next(request)

        token = auth[len("Bearer "):]
        key = "rl:" + hashlib.sha256(token.encode()).hexdigest()[:16]

        try:
            r = aioredis.from_url(REDIS_URL, decode_responses=True)
            now = time.time()
            pipe = r.pipeline()
            pipe.zadd(key, {str(now): now})
            pipe.zremrangebyscore(key, 0, now - WINDOW)
            pipe.zcard(key)
            pipe.expire(key, WINDOW + 10)
            results = await pipe.execute()
            await r.aclose()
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
