from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.http.middleware.auth import require_auth
from app.main import app


class _MockAgent:
    id = "agent-test"
    name = "test-agent"


def _make_pipeline_mock(zcard_return: int) -> MagicMock:
    pipe = AsyncMock()
    pipe.zadd = AsyncMock(return_value=1)
    pipe.zremrangebyscore = AsyncMock(return_value=0)
    pipe.zcard = AsyncMock(return_value=zcard_return)
    pipe.expire = AsyncMock(return_value=1)
    pipe.execute = AsyncMock(return_value=[1, 0, zcard_return, 1])
    pipe.__aenter__ = AsyncMock(return_value=pipe)
    pipe.__aexit__ = AsyncMock(return_value=False)
    return pipe


def _make_redis_mock(zcard_return: int) -> MagicMock:
    r = AsyncMock()
    pipe = _make_pipeline_mock(zcard_return)
    r.pipeline = MagicMock(return_value=pipe)
    r.aclose = AsyncMock()
    return r


@pytest_asyncio.fixture
async def client():
    app.dependency_overrides[require_auth] = lambda: _MockAgent()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_rate_limit_exceeded_returns_429(client):
    redis_mock = _make_redis_mock(zcard_return=61)
    with patch("app.http.middleware.rate_limit.aioredis.from_url", return_value=redis_mock):
        resp = await client.get("/health", headers={"Authorization": "Bearer fake-token-123"})
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    assert resp.json()["detail"] == "rate limit exceeded"


async def test_rate_limit_independent_per_token(client):
    call_count = 0

    def side_effect(url, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _make_redis_mock(zcard_return=61)
        return _make_redis_mock(zcard_return=1)

    with patch("app.http.middleware.rate_limit.aioredis.from_url", side_effect=side_effect):
        resp1 = await client.get("/health", headers={"Authorization": "Bearer token-one"})
        resp2 = await client.get("/health", headers={"Authorization": "Bearer token-two"})

    assert resp1.status_code == 429
    assert resp2.status_code != 429


async def test_rate_limit_redis_unavailable_fails_open(client):
    with patch(
        "app.http.middleware.rate_limit.aioredis.from_url",
        side_effect=ConnectionError("Redis down"),
    ):
        resp = await client.get("/health", headers={"Authorization": "Bearer fake-token-123"})
    assert resp.status_code != 429


async def test_rate_limit_skipped_for_unauthenticated(client):
    redis_mock = _make_redis_mock(zcard_return=0)
    with patch("app.http.middleware.rate_limit.aioredis.from_url", return_value=redis_mock) as mock_from_url:
        resp = await client.get("/health")
    assert resp.status_code != 429
    mock_from_url.assert_not_called()
