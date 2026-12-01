from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.http.middleware.auth import require_auth
from app.usecases import sprint_planner as svc

router = APIRouter()


class SuggestTicketsRequest(BaseModel):
    top_n: int = 5


class FindRelatedRequest(BaseModel):
    ticket_id: str
    threshold: float = 0.80
    top_n: int = 10


class PlanSprintRequest(BaseModel):
    capacity_points: int = 15


@router.post("/sprints/{sprint_id}/suggest-tickets")
async def suggest_tickets(
    sprint_id: int,
    body: SuggestTicketsRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await svc.suggest_tickets(db, sprint_id, body.top_n)
    if result is None:
        raise HTTPException(status_code=404, detail="Sprint not found")
    return result


@router.post("/boards/{board_id}/plan-sprint")
async def plan_sprint_endpoint(
    board_id: int,
    body: PlanSprintRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    return await svc.plan_sprint(db, board_id, body.capacity_points)


@router.post("/tickets/find-related")
async def find_related_tickets(
    body: FindRelatedRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await svc.find_related_tickets(db, body.ticket_id, body.threshold, body.top_n)
    if result is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return result
