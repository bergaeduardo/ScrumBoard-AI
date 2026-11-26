import hashlib
import json
import os

import redis.asyncio as aioredis
from dotenv import load_dotenv

load_dotenv()

_TTL = 24 * 60 * 60  # 24 hours


class IdempotencyStore:
    def __init__(self, redis_url: str | None = None) -> None:
        self._url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379/0")

    def _key(self, endpoint: str, idempotency_key: str) -> str:
        raw = f"{endpoint}:{idempotency_key}"
        return "idem:" + hashlib.sha256(raw.encode()).hexdigest()

    async def get(self, endpoint: str, idempotency_key: str) -> dict | None:
        async with aioredis.from_url(self._url, decode_responses=True) as client:
            value = await client.get(self._key(endpoint, idempotency_key))
        return json.loads(value) if value is not None else None

    async def set(self, endpoint: str, idempotency_key: str, response: dict) -> None:
        async with aioredis.from_url(self._url, decode_responses=True) as client:
            await client.setex(self._key(endpoint, idempotency_key), _TTL, json.dumps(response))
