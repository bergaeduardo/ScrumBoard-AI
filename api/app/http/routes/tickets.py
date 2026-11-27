from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.state_machine import DomainError
from app.http.middleware.auth import require_auth
from app.usecases import tickets as svc

router = APIRouter()


class CreateTicketRequest(BaseModel):
    id: str
    sprint_id: int | None = None
    type: str
    title: str
    body: str | None = None
    estimate: str | None = None
    files_touched: list[str] = []


class SubmitReviewRequest(BaseModel):
    commit_sha: str


class RejectRequest(BaseModel):
    comment: str


class TransitionRequest(BaseModel):
    status: str


def _ticket_dict(t) -> dict:
    return {
        "id": t.id,
        "sprint_id": t.sprint_id,
        "type": t.type,
        "title": t.title,
        "status": t.status,
        "assignee_id": t.assignee_id,
        "files_touched": t.files_touched,
        "commit_sha": t.commit_sha,
        "rework_count": t.rework_count,
        "created_at": t.created_at,
    }


@router.post("/tickets", status_code=201)
async def create_ticket(
    body: CreateTicketRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    ticket = await svc.create_ticket(db, body.model_dump())
    return _ticket_dict(ticket)


@router.get("/tickets")
async def list_tickets(
    sprint_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    tickets = await svc.list_tickets(db, sprint_id=sprint_id)
    return [_ticket_dict(t) for t in tickets]


@router.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    ticket = await svc.get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return _ticket_dict(ticket)


@router.post("/tickets/{ticket_id}/claim")
async def claim_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    try:
        ticket = await svc.claim(db, ticket_id, agent.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ticket_dict(ticket)


@router.post("/tickets/{ticket_id}/submit_review")
async def submit_review(
    ticket_id: str,
    body: SubmitReviewRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    try:
        ticket = await svc.submit_review(db, ticket_id, body.commit_sha, agent.id)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ticket_dict(ticket)


@router.post("/tickets/{ticket_id}/complete")
async def complete_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    try:
        ticket = await svc.complete(db, ticket_id, agent.id)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ticket_dict(ticket)


@router.post("/tickets/{ticket_id}/transition")
async def transition_ticket(
    ticket_id: str,
    body: TransitionRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    try:
        ticket = await svc.transition_ticket(db, ticket_id, body.status, agent.id)
    except (DomainError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ticket_dict(ticket)


@router.post("/tickets/{ticket_id}/reject")
async def reject_ticket(
    ticket_id: str,
    body: RejectRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    try:
        ticket = await svc.reject(db, ticket_id, agent.id, body.comment)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ticket_dict(ticket)
