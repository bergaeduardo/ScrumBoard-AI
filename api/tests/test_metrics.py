import json
import logging
import pathlib
import sys

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_metrics_endpoint_returns_prometheus_format(client):
    r = await client.get("/metrics")
    assert r.status_code == 200
    ct = r.headers["content-type"]
    assert "text/plain" in ct
    assert "version=0.0.4" in ct
    assert "ticket_transitions_total" in r.text


async def test_transition_counter_increments(client):
    from app.http.routes.metrics import ticket_transitions_total

    before = ticket_transitions_total._value.get()

    # Middleware counts every POST /tickets/{id}/transition regardless of auth result
    await client.post("/tickets/T-1/transition", json={"status": "in_review"})

    after = ticket_transitions_total._value.get()
    assert after == before + 1


async def test_structured_log_format():
    from app.adapters.logging import JSONFormatter

    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="scrumboard.api",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="request",
        args=(),
        exc_info=None,
    )
    record.method = "GET"       # type: ignore[attr-defined]
    record.path = "/health"     # type: ignore[attr-defined]
    record.status_code = 200    # type: ignore[attr-defined]
    record.duration_ms = 1.5    # type: ignore[attr-defined]

    output = formatter.format(record)
    data = json.loads(output)

    assert data["method"] == "GET"
    assert data["path"] == "/health"
    assert data["status_code"] == 200
    assert data["duration_ms"] == 1.5


async def test_mcp_tool_calls_counter():
    mcp_server_path = str(pathlib.Path(__file__).parent.parent.parent / "mcp-server")
    if mcp_server_path not in sys.path:
        sys.path.insert(0, mcp_server_path)

    from metrics import mcp_tool_calls_total
    from prometheus_client import Counter

    assert isinstance(mcp_tool_calls_total, Counter)
    mcp_tool_calls_total.labels(tool_name="list_tickets").inc()
    assert mcp_tool_calls_total.labels(tool_name="list_tickets")._value.get() >= 1
