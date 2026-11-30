from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_health_returns_ok():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_ready_returns_ok_when_both_up():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock()
    mock_redis.aclose = AsyncMock()

    with (
        patch("app.http.routes.health.AsyncSessionLocal", return_value=mock_session),
        patch("app.http.routes.health.aioredis.from_url", return_value=mock_redis),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/ready")

    assert resp.status_code == 200
    data = resp.json()
    assert data["db"] == "ok"
    assert data["redis"] == "ok"


async def test_ready_returns_503_when_db_fails():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=Exception("db down"))
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock()
    mock_redis.aclose = AsyncMock()

    with (
        patch("app.http.routes.health.AsyncSessionLocal", return_value=mock_session),
        patch("app.http.routes.health.aioredis.from_url", return_value=mock_redis),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/ready")

    assert resp.status_code == 503
    assert resp.json()["db"] == "fail"
    assert resp.json()["redis"] == "ok"


async def test_ready_returns_503_when_redis_fails():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock(side_effect=Exception("redis down"))
    mock_redis.aclose = AsyncMock()

    with (
        patch("app.http.routes.health.AsyncSessionLocal", return_value=mock_session),
        patch("app.http.routes.health.aioredis.from_url", return_value=mock_redis),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/ready")

    assert resp.status_code == 503
    assert resp.json()["db"] == "ok"
    assert resp.json()["redis"] == "fail"
