import json
import logging
import os
from datetime import datetime, timezone
from typing import AsyncGenerator

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_BOARD_CHANNEL = "scrumboard:board:{board_id}"


def _channel(board_id: int) -> str:
    return _BOARD_CHANNEL.format(board_id=board_id)


async def publish_board_event(board_id: int, event_type: str, payload: dict) -> None:
    event = {
        "event_type": event_type,
        "board_id": board_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    try:
        async with aioredis.from_url(REDIS_URL) as r:
            await r.publish(_channel(board_id), json.dumps(event))
    except Exception as e:
        logger.warning("event_bus publish failed: %s", e)


async def subscribe_board(board_id: int) -> AsyncGenerator[dict, None]:
    r = aioredis.from_url(REDIS_URL)
    ps = r.pubsub()
    try:
        await ps.subscribe(_channel(board_id))
    except Exception as e:
        logger.error("event_bus subscribe failed: %s", e)
        await r.aclose()
        raise

    try:
        async for message in ps.listen():
            if message.get("type") == "message":
                try:
                    yield json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue
    finally:
        await r.aclose()
