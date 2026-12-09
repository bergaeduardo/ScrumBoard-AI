from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Sprint
from app.http.middleware.auth import require_auth
from app.usecases import sprint_report as sprint_report_svc
from app.usecases.sprints import (
    create_sprint,
    get_sprint_close_blockers,
    get_sprint_metrics,
    get_sprint_summary,
)

router = APIRouter()


class CreateSprintRequest(BaseModel):
    name: str
    start_date: date | None = None
    end_date: date | None = None


class PatchSprintRequest(BaseModel):
    status: str


def _sprint_dict(sprint: Sprint) -> dict:
    return {
        "id": sprint.id,
        "board_id": sprint.board_id,
        "goal": sprint.goal,
        "starts_at": str(sprint.starts_at) if sprint.starts_at else None,
        "ends_at": str(sprint.ends_at) if sprint.ends_at else None,
        "status": sprint.status,
        "capacity_points": sprint.capacity_points,
        "created_at": sprint.created_at,
    }


@router.get("/boards/{board_id}/sprints")
async def list_sprints_endpoint(
    board_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await db.execute(select(Sprint).where(Sprint.board_id == board_id))
    return [_sprint_dict(s) for s in result.scalars().all()]


@router.post("/boards/{board_id}/sprints", status_code=201)
async def create_sprint_endpoint(
    board_id: int,
    body: CreateSprintRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    sprint = await create_sprint(db, board_id, body.name, body.start_date, body.end_date)
    return _sprint_dict(sprint)


@router.patch("/sprints/{sprint_id}")
async def patch_sprint_endpoint(
    sprint_id: int,
    body: PatchSprintRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalar_one_or_none()
    if sprint is None:
        raise HTTPException(status_code=404, detail="Sprint not found")
    if body.status == "closed":
        blockers = await get_sprint_close_blockers(db, sprint_id)
        if blockers:
            raise HTTPException(
                status_code=409,
                detail={"message": "Sprint has unverified tickets", "blocked_tickets": blockers},
            )
    sprint.status = body.status
    await db.commit()
    await db.refresh(sprint)
    return _sprint_dict(sprint)


@router.get("/sprints/{sprint_id}/summary")
async def get_sprint_summary_endpoint(
    sprint_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    summary = await get_sprint_summary(db, sprint_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Sprint not found")
    return summary


@router.post("/sprints/{sprint_id}/report")
async def generate_sprint_report_endpoint(
    sprint_id: int,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    report = await sprint_report_svc.generate_report(db, sprint_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Sprint not found")
    return report


@router.get("/boards/{board_id}/sprints/{sprint_id}")
async def get_sprint_metrics_endpoint(
    board_id: int,
    sprint_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    metrics = await get_sprint_metrics(db, sprint_id)
    if metrics is None:
        raise HTTPException(status_code=404, detail="Sprint not found")
    return metrics
