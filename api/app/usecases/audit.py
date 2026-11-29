from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AuditEntry


async def record(
    db: AsyncSession,
    actor_id: int,
    resource_type: str,
    resource_id: str,
    action: str,
    payload: dict | None = None,
) -> None:
    db.add(
        AuditEntry(
            actor_id=actor_id,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            payload=payload or {},
        )
    )
    await db.flush()


async def query_entries(
    db: AsyncSession,
    resource_type: str,
    resource_id: str,
    offset: int = 0,
    limit: int = 50,
) -> dict:
    result = await db.execute(
        select(AuditEntry)
        .where(AuditEntry.resource_type == resource_type, AuditEntry.resource_id == resource_id)
        .order_by(AuditEntry.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    entries = result.scalars().all()
    return {
        "items": [
            {
                "id": e.id,
                "actor_id": e.actor_id,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "action": e.action,
                "payload": e.payload,
                "created_at": e.created_at,
            }
            for e in entries
        ],
        "total": len(entries),
        "offset": offset,
        "limit": limit,
    }
