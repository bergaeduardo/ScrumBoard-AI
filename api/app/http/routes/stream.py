import asyncio
import json
import logging
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.adapters import pubsub
from app.adapters.pubsub import PubSubUnavailableError
from app.http.middleware.auth import require_auth

logger = logging.getLogger(__name__)
router = APIRouter()


async def _event_stream(request: Request) -> AsyncGenerator[str, None]:
    try:
        async for event in pubsub.subscribe():
            yield f"data: {json.dumps(event)}\n\n"
    except PubSubUnavailableError as e:
        logger.error("PubSub unavailable: %s", e)
        yield 'data: {"error":"pubsub_unavailable"}\n\n'
        while True:
            await asyncio.sleep(10)
            yield "data: {}\n\n"


@router.get("/stream")
async def stream(
    request: Request,
    _agent=Depends(require_auth),
):
    return StreamingResponse(
        _event_stream(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
