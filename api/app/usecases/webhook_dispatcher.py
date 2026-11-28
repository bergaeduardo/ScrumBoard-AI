import hashlib
import hmac
import json
import logging
import os

import httpx
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Webhook, WebhookDelivery

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_RETRY_QUEUE = "scrumboard:webhook_retries"
_MAX_ATTEMPTS = 3


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def dispatch(db: AsyncSession, event_type: str, payload: dict) -> None:
    result = await db.execute(
        select(Webhook).where(Webhook.event_filter == event_type)
    )
    webhooks = result.scalars().all()

    for wh in webhooks:
        delivery = WebhookDelivery(
            webhook_id=wh.id,
            event_type=event_type,
            payload=payload,
            status="pending",
            attempt_count=0,
        )
        db.add(delivery)
        await db.flush()  # get delivery.id before commit

        await _attempt_delivery(db, delivery, wh.url, wh.secret)

    await db.commit()


async def _attempt_delivery(
    db: AsyncSession,
    delivery: WebhookDelivery,
    url: str,
    secret: str,
) -> None:
    body = json.dumps(delivery.payload).encode()
    signature = _sign(secret, body)
    headers = {
        "Content-Type": "application/json",
        "X-Signature-SHA256": signature,
    }

    delivery.attempt_count += 1
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, content=body, headers=headers)
            resp.raise_for_status()
        delivery.status = "delivered"
        delivery.last_error = None
    except Exception as exc:
        delivery.last_error = str(exc)
        if delivery.attempt_count < _MAX_ATTEMPTS:
            delivery.status = "retrying"
            await _enqueue_retry(delivery.id, delivery.attempt_count)
        else:
            delivery.status = "failed"


async def _enqueue_retry(delivery_id: int, attempt: int) -> None:
    job = json.dumps({"delivery_id": delivery_id, "attempt": attempt})
    try:
        async with aioredis.from_url(REDIS_URL) as r:
            await r.rpush(_RETRY_QUEUE, job)
    except Exception as exc:
        logger.warning("Failed to enqueue webhook retry: %s", exc)


async def retry_delivery(db: AsyncSession, delivery_id: int) -> WebhookDelivery | None:
    result = await db.execute(
        select(WebhookDelivery).where(WebhookDelivery.id == delivery_id)
    )
    delivery = result.scalar_one_or_none()
    if delivery is None or delivery.status not in ("retrying", "pending"):
        return delivery

    wh_result = await db.execute(
        select(Webhook).where(Webhook.id == delivery.webhook_id)
    )
    wh = wh_result.scalar_one_or_none()
    if wh is None:
        delivery.status = "failed"
        delivery.last_error = "Webhook not found"
        await db.commit()
        return delivery

    await _attempt_delivery(db, delivery, wh.url, wh.secret)
    await db.commit()
    return delivery


async def list_deliveries(db: AsyncSession, webhook_id: int) -> list[WebhookDelivery]:
    result = await db.execute(
        select(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == webhook_id)
        .order_by(WebhookDelivery.created_at.desc())
    )
    return list(result.scalars().all())
