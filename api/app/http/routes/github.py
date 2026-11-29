import hashlib
import hmac
import logging
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import GithubEvent
from app.usecases import github_linker

logger = logging.getLogger(__name__)
router = APIRouter()

_SECRET = os.environ.get("GITHUB_WEBHOOK_SECRET", "")


def _verify_signature(body: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    expected = "sha256=" + hmac.new(_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/github/webhook")
async def receive_github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
    x_github_delivery: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    body = await request.body()

    if not _verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="invalid signature")

    event_type = x_github_event or "unknown"
    delivery_id = x_github_delivery or "no-delivery-id"
    payload = await request.json()

    event = GithubEvent(
        delivery_id=delivery_id,
        event_type=event_type,
        payload=payload,
    )
    db.add(event)
    await db.commit()

    logger.info("GitHub event received: %s delivery=%s", event_type, delivery_id)

    if event_type == "pull_request":
        await github_linker.handle_pull_request(db, payload)
    elif event_type == "push":
        await github_linker.handle_push(db, payload)

    return {"status": "accepted"}
