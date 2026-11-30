import asyncio
import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.adapters import event_bus
from app.adapters.db import get_db
from app.http.middleware.auth import require_auth
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()


async def _board_event_stream(board_id: int, request: Request) -> AsyncGenerator[str, None]:
    try:
        async for event in event_bus.subscribe_board(board_id):
            if await request.is_disconnected():
                break
            yield f"data: {json.dumps(event)}\n\n"
    except Exception:
        yield 'data: {"error":"subscribe_failed"}\n\n'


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
