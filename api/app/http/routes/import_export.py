import yaml
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.adapters.idempotency import IdempotencyStore
from app.http.middleware.auth import require_auth
from app.usecases.import_export import ImportExportService

router = APIRouter()

_store = IdempotencyStore()
_svc = ImportExportService()

_ENDPOINT = "POST:/import"


@router.post("/import", status_code=201)
async def import_ticket(
    request: Request,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    cached = await _store.get(_ENDPOINT, idempotency_key)
    if cached is not None:
        return JSONResponse(content=cached, status_code=200)

    yaml_str = (await request.body()).decode("utf-8")
    try:
        ticket = await _svc.import_ticket(db, yaml_str, agent.id)
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))

    response_data = {
        "id": ticket.id,
        "type": ticket.type,
        "title": ticket.title,
        "status": ticket.status,
    }
    await _store.set(_ENDPOINT, idempotency_key, response_data)
    return JSONResponse(content=response_data, status_code=201)


@router.get("/tickets/{ticket_id}/export")
async def export_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    data = await _svc.export_ticket(db, ticket_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return Response(content=yaml.dump(data, allow_unicode=True, sort_keys=False), media_type="application/x-yaml")
