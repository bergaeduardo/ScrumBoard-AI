"""Tests for SCRUM-077 — Idempotency-Key dependency + import/export router.

All three tests run without a real Postgres connection (pytest.mark.no_db).
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from app.http.idempotency import (
    _clear_cache_for_tests,
    get_cached,
    put_cache,
    require_idempotency_key,
)

pytestmark = pytest.mark.no_db

# ── Minimal test application ──────────────────────────────────────────────────

_mini = FastAPI()

# Shared mutable state so tests can inspect handler invocations.
_state: dict = {"call_count": 0, "last_key": None}


@_mini.post("/mutate")
async def _mini_mutate(idem_key: str = Depends(require_idempotency_key)):
    """Route that uses require_idempotency_key and the in-memory cache."""
    cached = get_cached(idem_key)
    if cached is not None:
        status, body = cached
        return JSONResponse(content=body, status_code=status)
    _state["call_count"] += 1
    _state["last_key"] = idem_key
    result = {"mutated": True, "seq": _state["call_count"]}
    put_cache(idem_key, 200, result)
    return JSONResponse(content=result, status_code=200)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(autouse=True)
async def _reset_state():
    """Clear the in-memory cache and counters before and after each test."""
    _state["call_count"] = 0
    _state["last_key"] = None
    _clear_cache_for_tests()
    yield
    _clear_cache_for_tests()


@pytest_asyncio.fixture
async def mini_client():
    async with AsyncClient(transport=ASGITransport(app=_mini), base_url="http://test") as c:
        yield c


# ── Test 1 — replay returns same response ────────────────────────────────────

async def test_replay_returns_same_response(mini_client):
    """
    AC-1: Same key on a second call returns the cached response without
          calling the handler again (no duplicate events).
          Without a key the request returns 400 (header is required).
    """
    # 1. No header → 400; Idempotency-Key is required for mutation endpoints.
    resp_no_key = await mini_client.post("/mutate")
    assert resp_no_key.status_code == 400, (
        f"Expected 400 when Idempotency-Key is missing, got {resp_no_key.status_code}"
    )
    assert _state["call_count"] == 0, "Handler must not be called when header is missing"

    # 2. First call with explicit key → 200, business logic executes.
    key = "client-idempotency-key-abc123"
    resp1 = await mini_client.post("/mutate", headers={"Idempotency-Key": key})
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["mutated"] is True
    assert _state["call_count"] == 1, "Handler should have run exactly once"

    # 3. Second call with same key → same body, handler NOT invoked again.
    resp2 = await mini_client.post("/mutate", headers={"Idempotency-Key": key})
    assert resp2.status_code == 200, (
        f"Replay should return 200 from cache, got {resp2.status_code}"
    )
    assert resp2.json() == body1, "Replayed response body must be identical to the first"
    assert _state["call_count"] == 1, (
        f"Handler called {_state['call_count']} times — should still be 1 (no duplicate events for same key)"
    )


# ── Test 2 — event stores client key ─────────────────────────────────────────

async def test_event_stores_client_key():
    """
    AC-2: events.idempotency_key stores the client-supplied key, not a random uuid4.
    """
    from app.usecases.tickets import _write_event

    captured: list = []

    class _FakeSession:
        def add(self, obj):
            captured.append(obj)

    client_key = "my-deterministic-client-key-XYZ"
    await _write_event(
        db=_FakeSession(),  # type: ignore[arg-type]
        event_type="ticket.claimed",
        actor_id=99,
        ticket_id="TEST-001",
        payload={"files_touched": []},
        idempotency_key=client_key,
    )

    assert len(captured) == 1, "Expected exactly one Event to be added to the session"
    event = captured[0]
    assert event.idempotency_key == client_key, (
        f"event.idempotency_key should be {client_key!r}, got {event.idempotency_key!r}"
    )


# ── Test 3 — import/export router is mounted in main app ─────────────────────

def _collect_route_paths(routes) -> set[tuple[str, str]]:
    """Recursively collect (path, METHOD) tuples from a FastAPI/Starlette route list.

    FastAPI wraps included routers in ``_IncludedRouter`` dataclasses; we
    unwrap them so the assertion works regardless of the router nesting depth.
    """
    result: set[tuple[str, str]] = set()
    for route in routes:
        if type(route).__name__ == "_IncludedRouter":
            # Unwrap the included router and recurse into its routes.
            subroutes = getattr(route.original_router, "routes", [])
            result |= _collect_route_paths(subroutes)
        elif hasattr(route, "path") and hasattr(route, "methods") and route.methods:
            for method in route.methods:
                result.add((route.path, method.upper()))
    return result


async def test_import_export_mounted():
    """
    AC-3: POST /import and GET /tickets/{id}/export are reachable from the main
    app (import_export router is mounted in main.py).
    """
    from app.main import app as main_app  # noqa: PLC0415

    registered = _collect_route_paths(main_app.router.routes)

    assert ("/import", "POST") in registered, (
        f"POST /import not found in main app — did you mount import_export_router in main.py?\n"
        f"Registered paths: {sorted(p for p, _ in registered)}"
    )
    assert ("/tickets/{ticket_id}/export", "GET") in registered, (
        f"GET /tickets/{{ticket_id}}/export not found in main app — import_export router missing?\n"
        f"Registered paths: {sorted(p for p, _ in registered)}"
    )
