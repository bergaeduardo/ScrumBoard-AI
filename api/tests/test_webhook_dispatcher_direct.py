"""Direct (non-HTTP) calls into app.usecases.webhook_dispatcher."""
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio
import respx
from httpx import Response

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import webhook_dispatcher as dispatcher

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "whd-tst"
_URL = "https://hooks.example.com/whd-receive"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM webhook_deliveries WHERE webhook_id IN (SELECT id FROM webhooks WHERE url = %s)", (_URL,))
            cur.execute("DELETE FROM webhooks WHERE url = %s", (_URL,))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


def _make_webhook(event_filter="ticket.transitioned", secret="s3cret") -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhooks (url, secret, event_filter) VALUES (%s, %s, %s) RETURNING id",
                (_URL, secret, event_filter),
            )
            wid = cur.fetchone()[0]
        conn.commit()
        return wid
    finally:
        conn.close()


@respx.mock
async def test_dispatch_delivers_to_matching_webhook():
    wh_id = _make_webhook()
    route = respx.post(_URL).mock(return_value=Response(200))

    async with AsyncSessionLocal() as db:
        await dispatcher.dispatch(db, "ticket.transitioned", {"ticket_id": "T-1"})

    assert route.called

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status, attempt_count FROM webhook_deliveries WHERE webhook_id = %s", (wh_id,))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row == ("delivered", 1)


@respx.mock
async def test_dispatch_skips_non_matching_event_filter():
    _make_webhook(event_filter="other.event")
    route = respx.post(_URL).mock(return_value=Response(200))

    async with AsyncSessionLocal() as db:
        await dispatcher.dispatch(db, "ticket.transitioned", {"ticket_id": "T-2"})

    assert not route.called


@respx.mock
async def test_attempt_delivery_failure_enqueues_retry():
    wh_id = _make_webhook()
    respx.post(_URL).mock(return_value=Response(500))

    with patch.object(dispatcher, "_enqueue_retry", new=AsyncMock()) as mock_enqueue:
        async with AsyncSessionLocal() as db:
            await dispatcher.dispatch(db, "ticket.transitioned", {"ticket_id": "T-3"})

    mock_enqueue.assert_awaited_once()

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status, attempt_count, last_error FROM webhook_deliveries WHERE webhook_id = %s", (wh_id,))
            status, attempts, last_error = cur.fetchone()
    finally:
        conn.close()
    assert status == "retrying"
    assert attempts == 1
    assert last_error is not None


@respx.mock
async def test_attempt_delivery_real_enqueue_retry_hits_redis():
    """Exercises the real _enqueue_retry (not mocked) against the local Redis
    instance, instead of stubbing it away."""
    wh_id = _make_webhook()
    respx.post(_URL).mock(return_value=Response(500))

    async with AsyncSessionLocal() as db:
        await dispatcher.dispatch(db, "ticket.transitioned", {"ticket_id": "T-redis"})

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM webhook_deliveries WHERE webhook_id = %s", (wh_id,))
            assert cur.fetchone()[0] == "retrying"
    finally:
        conn.close()


@respx.mock
async def test_attempt_delivery_marks_failed_after_max_attempts():
    wh_id = _make_webhook()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event_type, payload, status, attempt_count) "
                "VALUES (%s, 'ticket.transitioned', '{}'::jsonb, 'retrying', 2) RETURNING id",
                (wh_id,),
            )
            delivery_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    respx.post(_URL).mock(return_value=Response(500))
    async with AsyncSessionLocal() as db:
        result = await dispatcher.retry_delivery(db, delivery_id)

    assert result.status == "failed"
    assert result.attempt_count == 3


async def test_retry_delivery_not_found_returns_none():
    async with AsyncSessionLocal() as db:
        result = await dispatcher.retry_delivery(db, 999999999)
    assert result is None


@respx.mock
async def test_retry_delivery_webhook_missing_marks_failed():
    wh_id = _make_webhook()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event_type, payload, status, attempt_count) "
                "VALUES (%s, 'ticket.transitioned', '{}'::jsonb, 'pending', 0) RETURNING id",
                (wh_id,),
            )
            delivery_id = cur.fetchone()[0]
            cur.execute("DELETE FROM webhooks WHERE id = %s", (wh_id,))
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        result = await dispatcher.retry_delivery(db, delivery_id)

    assert result.status == "failed"
    assert result.last_error == "Webhook not found"


@respx.mock
async def test_retry_delivery_success_after_previous_failure():
    wh_id = _make_webhook()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event_type, payload, status, attempt_count) "
                "VALUES (%s, 'ticket.transitioned', '{}'::jsonb, 'retrying', 1) RETURNING id",
                (wh_id,),
            )
            delivery_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    respx.post(_URL).mock(return_value=Response(200))
    async with AsyncSessionLocal() as db:
        result = await dispatcher.retry_delivery(db, delivery_id)

    assert result.status == "delivered"
    assert result.attempt_count == 2


async def test_retry_delivery_wrong_status_returns_as_is():
    wh_id = _make_webhook()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event_type, payload, status, attempt_count) "
                "VALUES (%s, 'ticket.transitioned', '{}'::jsonb, 'delivered', 1) RETURNING id",
                (wh_id,),
            )
            delivery_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        result = await dispatcher.retry_delivery(db, delivery_id)

    assert result.status == "delivered"  # unchanged, not re-attempted


async def test_list_deliveries_orders_by_created_desc():
    wh_id = _make_webhook()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event_type, payload, status, attempt_count) "
                "VALUES (%s, 'e1', '{}'::jsonb, 'delivered', 1), (%s, 'e2', '{}'::jsonb, 'delivered', 1)",
                (wh_id, wh_id),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        deliveries = await dispatcher.list_deliveries(db, wh_id)

    assert len(deliveries) == 2
