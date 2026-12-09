import asyncio
import json
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.adapters import event_bus
from app.http.middleware.auth import require_auth

router = APIRouter()

_HEARTBEAT_INTERVAL = 15  # seconds


async def _board_event_stream(board_id: int, request: Request) -> AsyncGenerator[str, None]:
    # Flush headers immediately so the browser's EventSource receives onopen
    yield ": connected\n\n"

    queue: asyncio.Queue = asyncio.Queue()

    async def _listen() -> None:
        try:
            async for event in event_bus.subscribe_board(board_id):
                await queue.put(event)
        except asyncio.CancelledError:
            pass

    task = asyncio.create_task(_listen())
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(queue.get(), timeout=_HEARTBEAT_INTERVAL)
                yield f"data: {json.dumps(event)}\n\n"
            except TimeoutError:
                yield ": heartbeat\n\n"
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@router.get("/boards/{board_id}/subscribe")
async def subscribe_board(
    board_id: int,
    request: Request,
    _agent=Depends(require_auth),
):
    return StreamingResponse(
        _board_event_stream(board_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
