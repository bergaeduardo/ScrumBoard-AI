import asyncio
import json
from unittest.mock import MagicMock

import pytest_asyncio
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient

from app.adapters import pubsub
from app.adapters.pubsub import PubSubUnavailableError
from app.http.middleware.auth import require_auth
from app.http.routes.stream import _event_stream
from app.http.routes.stream import router as stream_router
from app.http.routes.stream import stream as stream_route

_mock_agent = MagicMock()
_mock_agent.id = 1


def _make_app() -> FastAPI:
    app = FastAPI()
    app.dependency_overrides[require_auth] = lambda: _mock_agent
    app.include_router(stream_router)
    return app


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=_make_app()), base_url="http://test") as c:
        yield c


# AC1: GET /stream returns Content-Type: text/event-stream
async def test_sse_endpoint_content_type(client, monkeypatch):
    # Mock subscribe to yield one item so the stream ends naturally
    # (httpx ASGI transport buffers the full body before returning)
    async def mock_subscribe():
        yield {"test": "heartbeat"}

    monkeypatch.setattr(pubsub, "subscribe", mock_subscribe)

    async with client.stream("GET", "/stream") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]


# AC2: publish event to Redis → SSE generator delivers it within 2s
async def test_state_change_publishes_to_sse():
    # Test through the _event_stream generator directly — avoids httpx ASGI
    # buffering limitation while covering the full pub/sub + SSE pipeline.
    event_data = {"type": "ticket.claimed", "ticket_id": "sse-test-123"}
    received_chunks: list[str] = []

    mock_request = MagicMock()

    async def collect_first_event() -> None:
        async for chunk in _event_stream(mock_request):
            if chunk.startswith("data: "):
                received_chunks.append(chunk)
                break

    task = asyncio.create_task(collect_first_event())
    await asyncio.sleep(0.2)
    await pubsub.publish(event_data)
    await asyncio.wait_for(task, timeout=2.0)

    assert len(received_chunks) == 1
    received_event = json.loads(received_chunks[0][len("data: "):].strip())
    assert received_event == event_data


# AC3: Redis failure → stream stays open (200), error message in first chunk
async def test_redis_failure_graceful_degradation(monkeypatch):
    async def bad_subscribe():
        raise PubSubUnavailableError("Redis down for test")
        yield  # mark as async generator

    monkeypatch.setattr(pubsub, "subscribe", bad_subscribe)

    mock_request = MagicMock()

    # Call the route handler directly — avoids httpx ASGI streaming deadlock.
    response = await stream_route(request=mock_request, _agent=_mock_agent)

    # AC3a: HTTP 200 (StreamingResponse, not a raised exception → no 500)
    assert response.status_code == 200
    assert isinstance(response, StreamingResponse)

    # AC3b: first SSE chunk reports the error
    gen = response.body_iterator
    first_chunk = await asyncio.wait_for(gen.__anext__(), timeout=1.0)
    content = first_chunk if isinstance(first_chunk, str) else first_chunk.decode()
    assert "pubsub_unavailable" in content

    # Clean up: close the heartbeat loop
    await gen.aclose()
