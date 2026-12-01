import csv
import io
import json
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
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
    format: Literal["json", "csv"] = Query("json"),
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await audit_svc.query_entries(db, resource_type, resource_id, offset, limit)

    if format == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=["id", "actor_id", "resource_type", "resource_id", "action", "payload", "created_at"],
        )
        writer.writeheader()
        for item in result["items"]:
            row = {**item, "payload": json.dumps(item.get("payload") or {})}
            writer.writerow(row)
        output.seek(0)
        filename = f"audit_{resource_type}_{resource_id}.csv"
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return result
