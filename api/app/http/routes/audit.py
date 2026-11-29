from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.http.middleware.auth import require_auth
from app.usecases import audit as audit_svc

router = APIRouter()


@router.get("/audit")
async def query_audit(
    resource_type: str = Query(...),
    resource_id: str = Query(...),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    return await audit_svc.query_entries(db, resource_type, resource_id, offset, limit)
