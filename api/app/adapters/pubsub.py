import json
import logging
import os
from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

CHANNEL = "scrumboard:events"
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


class PubSubUnavailableError(Exception):
    pass


async def publish(event_dict: dict) -> None:
    async with aioredis.from_url(REDIS_URL) as r:
        await r.publish(CHANNEL, json.dumps(event_dict))


async def subscribe() -> AsyncGenerator[dict, None]:
    r = aioredis.from_url(REDIS_URL)
    ps = r.pubsub()
    try:
        await ps.subscribe(CHANNEL)
    except Exception as e:
        logger.error("Redis subscribe failed: %s", e)
        try:
            await r.aclose()
        except Exception:
            pass
        raise PubSubUnavailableError(str(e)) from e

    try:
        async for message in ps.listen():
            if message["type"] == "message":
                yield json.loads(message["data"])
    finally:
        try:
            await r.aclose()
        except Exception:
            pass
