"""FastAPI dependency for Idempotency-Key header validation and in-memory replay cache.

Usage in a route:
    from app.http.idempotency import require_idempotency_key, get_cached, put_cache
    from fastapi.responses import JSONResponse

    @router.post("/tickets")
    async def create(body: ..., idem_key: str = Depends(require_idempotency_key)):
        cached = get_cached(idem_key)
        if cached is not None:
            status, body = cached
            return JSONResponse(content=body, status_code=status)
        result = await do_work(...)
        put_cache(idem_key, 201, result)
        return JSONResponse(content=result, status_code=201)
"""
from __future__ import annotations

from fastapi import Header, HTTPException

# In-memory response cache: idempotency_key -> (http_status_code, response_body)
_cache: dict[str, tuple[int, dict]] = {}


async def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    """FastAPI dependency — reads ``Idempotency-Key`` header.

    If the header is absent, raises HTTP 400. When the same key is supplied
    twice, the cached response is returned without re-executing the handler.
    """
    if not idempotency_key:
        raise HTTPException(
            status_code=400,
            detail="Idempotency-Key header is required for mutation endpoints",
        )
    return idempotency_key


def get_cached(key: str) -> tuple[int, dict] | None:
    """Return ``(status_code, body)`` for a previously stored key, or ``None``."""
    return _cache.get(key)


def put_cache(key: str, status_code: int, body: dict) -> None:
    """Store ``(status_code, body)`` under *key* for future replay requests."""
    _cache[key] = (status_code, body)


def _clear_cache_for_tests() -> None:
    """Reset the in-memory cache.  Call from test teardown only."""
    _cache.clear()
