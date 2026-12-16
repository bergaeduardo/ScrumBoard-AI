from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.http.middleware import rate_limit
from app.http.middleware.auth import require_auth
from app.main import app


@pytest.fixture(autouse=True)
def _reset_redis_client_cache():
    """The middleware caches a single Redis client (pool reuse, SCRUM-083).
    Reset it between tests so each test controls its own mock."""
    rate_limit._redis_client = None
    yield
    rate_limit._redis_client = None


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
    """Different tokens must have independent counters even though, since
    SCRUM-083, they share the same pooled Redis client (one call to
    from_url, a fresh pipeline per request)."""
    pipe_call_count = 0

    def pipeline_side_effect():
        nonlocal pipe_call_count
        pipe_call_count += 1
        zcard_return = 61 if pipe_call_count == 1 else 1
        return _make_pipeline_mock(zcard_return)

    redis_mock = AsyncMock()
    redis_mock.pipeline = MagicMock(side_effect=pipeline_side_effect)
    redis_mock.aclose = AsyncMock()

    with patch("app.http.middleware.rate_limit.aioredis.from_url", return_value=redis_mock) as mock_from_url:
        resp1 = await client.get("/health", headers={"Authorization": "Bearer token-one"})
        resp2 = await client.get("/health", headers={"Authorization": "Bearer token-two"})

    assert resp1.status_code == 429
    assert resp2.status_code != 429
    mock_from_url.assert_called_once()


async def test_rate_limit_redis_unavailable_fails_open(client):
    with patch(
        "app.http.middleware.rate_limit.aioredis.from_url",
        side_effect=ConnectionError("Redis down"),
    ):
        resp = await client.get("/health", headers={"Authorization": "Bearer fake-token-123"})
    assert resp.status_code != 429


async def test_anonymous_limited_by_ip(client):
    """SCRUM-083: unauthenticated requests are no longer exempt — they're rate
    limited by IP instead of being skipped entirely."""
    redis_mock = _make_redis_mock(zcard_return=61)
    with patch("app.http.middleware.rate_limit.aioredis.from_url", return_value=redis_mock) as mock_from_url:
        resp = await client.get("/health")
    assert resp.status_code == 429
    mock_from_url.assert_called_once()

    # The zadd key must be derived from the client IP, not a Bearer token.
    pipe = redis_mock.pipeline.return_value
    (key, _mapping), _kwargs = pipe.zadd.call_args
    assert key.startswith("rl:ip:")


async def test_rate_limit_reuses_redis_pool(client):
    """SCRUM-083: the middleware must reuse one Redis client/pool across
    requests instead of opening a new connection every time."""
    redis_mock = _make_redis_mock(zcard_return=1)
    with patch("app.http.middleware.rate_limit.aioredis.from_url", return_value=redis_mock) as mock_from_url:
        resp1 = await client.get("/health", headers={"Authorization": "Bearer token-one"})
        resp2 = await client.get("/health", headers={"Authorization": "Bearer token-one"})

    assert resp1.status_code != 429
    assert resp2.status_code != 429
    mock_from_url.assert_called_once()
    assert redis_mock.aclose.await_count == 0, "the pooled client must not be closed per-request"
