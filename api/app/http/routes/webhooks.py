from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, HttpUrl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Webhook
from app.http.middleware.auth import require_auth
from app.usecases import webhook_dispatcher as svc

router = APIRouter()


class RegisterWebhookRequest(BaseModel):
    url: HttpUrl
    secret: str
    event_filter: str = "ticket.transitioned"


def _delivery_dict(d) -> dict:
    return {
        "id": d.id,
        "webhook_id": d.webhook_id,
        "event_type": d.event_type,
        "status": d.status,
        "attempt_count": d.attempt_count,
        "last_error": d.last_error,
        "created_at": d.created_at,
    }


@router.post("/webhooks", status_code=201)
async def register_webhook(
    body: RegisterWebhookRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    wh = Webhook(
        url=str(body.url),
        secret=body.secret,
        event_filter=body.event_filter,
    )
    db.add(wh)
    await db.commit()
    await db.refresh(wh)
    return {"id": wh.id, "url": wh.url, "event_filter": wh.event_filter}


@router.get("/webhooks/{webhook_id}/deliveries")
async def get_deliveries(
    webhook_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await db.execute(select(Webhook).where(Webhook.id == webhook_id))
    wh = result.scalar_one_or_none()
    if wh is None:
        raise HTTPException(status_code=404, detail="Webhook not found")
    deliveries = await svc.list_deliveries(db, webhook_id)
    return [_delivery_dict(d) for d in deliveries]
