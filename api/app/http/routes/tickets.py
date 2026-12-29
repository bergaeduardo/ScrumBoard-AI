from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import AcceptanceCriterion, Comment, Event
from app.domain.rules import review_gate
from app.domain.state_machine import DomainError
from app.http.idempotency import IdempotencyScope, idempotency_scope
from app.http.middleware.auth import require_auth
from app.usecases import auto_assign as auto_assign_svc
from app.usecases import ticket_search as ticket_search_svc
from app.usecases import tickets as svc
from app.usecases.ticket_search import find_similar_tickets
from app.usecases.verification import (
    CriteriaFailedError,
    CriterionDefinitionError,
    DirtyWorktreeError,
    NoCriteriaError,
    StaleWorktreeError,
    WorktreeUnavailableError,
    resolve_worktree,
)

router = APIRouter()


class CreateTicketRequest(BaseModel):
    id: str
    sprint_id: int | None = None
    type: str
    title: str
    body: str | None = None
    estimate: str | None = None
    priority: str | None = None
    files_touched: list[str] = []


class SubmitReviewRequest(BaseModel):
    commit_sha: str


class RejectRequest(BaseModel):
    comment: str


class TransitionRequest(BaseModel):
    status: str


class CreateCommentRequest(BaseModel):
    body: str


class EditTicketRequest(BaseModel):
    estimate: str | None = None
    assignee_id: int | None = None


class CreateCriterionRequest(BaseModel):
    description: str
    runner: str
    target: str


class EditCriterionRequest(BaseModel):
    description: str | None = None
    runner: str | None = None
    target: str | None = None


def _resolve_actor(agent) -> tuple[int | None, str | None]:
    """Agentes llevan actor_id entero; humanos (JWT) llevan actor_sub string."""
    if isinstance(agent.id, int):
        return agent.id, None
    return None, agent.id if isinstance(agent.id, str) else None


def _ticket_dict(t) -> dict:
    return {
        "id": t.id,
        "sprint_id": t.sprint_id,
        "type": t.type,
        "title": t.title,
        "body": t.body,
        "estimate": t.estimate,
        "priority": t.priority,
        "status": t.status,
        "assignee_id": t.assignee_id,
        "files_touched": t.files_touched,
        "branch_name": t.branch_name,
        "assigned_port": t.assigned_port,
        "commit_sha": t.commit_sha,
        "rework_count": t.rework_count,
        "created_at": t.created_at,
    }


@router.post("/tickets", status_code=201)
async def create_ticket(
    body: CreateTicketRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    ticket = await svc.create_ticket(db, body.model_dump())
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(201, result)
    return JSONResponse(content=result, status_code=201)


@router.patch("/tickets/{ticket_id}")
async def edit_ticket(
    ticket_id: str,
    body: EditTicketRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    """SCRUM-104: Estimate/Assignee editables por un humano (o un agente) en
    cualquier ticket no terminal. No toca status — eso sigue siendo /transition."""
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No fields to update")
    actor_id, actor_sub = _resolve_actor(agent)
    try:
        ticket = await svc.edit_ticket_fields(db, ticket_id, actor_id, actor_sub, changes, idempotency_key=idem.key)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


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
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    try:
        ticket = await svc.claim(db, ticket_id, agent.id, idempotency_key=idem.key)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


@router.post("/tickets/{ticket_id}/auto-assign")
async def auto_assign_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await auto_assign_svc.auto_assign(db, ticket_id)
    if result.get("no_agents"):
        raise HTTPException(status_code=404, detail={"reason": "no_suitable_agent"})
    if result.get("no_match"):
        raise HTTPException(status_code=404, detail={"reason": "no_suitable_agent"})
    if result.get("conflict"):
        raise HTTPException(
            status_code=409,
            detail={"reason": "already_assigned", "assignee_id": result["assignee_id"]},
        )
    if result.get("not_found"):
        raise HTTPException(status_code=404, detail="Ticket not found")
    return {"agent_id": result["agent_id"], "score": result["score"]}


@router.post("/tickets/{ticket_id}/submit_review")
async def submit_review(
    ticket_id: str,
    body: SubmitReviewRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    try:
        ticket = await svc.submit_review(db, ticket_id, body.commit_sha, agent.id, idempotency_key=idem.key)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


@router.post("/tickets/{ticket_id}/verify")
async def verify_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    if not isinstance(agent.id, int) or agent.role_scrum != "reviewer":
        raise HTTPException(status_code=403, detail="Only agents with role 'reviewer' may verify tickets")
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)

    # El auto-review se rechaza antes de tocar el worktree: no depende de que
    # haya nada que ejecutar.
    current = await svc.get_ticket(db, ticket_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    try:
        review_gate(current, agent.id)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # El worktree lo resuelve la ruta: sin esto /verify aprobaría sin ejecutar nada.
    try:
        worktree_path = resolve_worktree(ticket_id)
    except WorktreeUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e))

    try:
        ticket = await svc.verify(
            db, ticket_id, agent.id, idempotency_key=idem.key, worktree_path=worktree_path
        )
    except WorktreeUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except StaleWorktreeError as e:
        raise HTTPException(status_code=409, detail={"reason": "stale_worktree", "message": str(e)})
    except DirtyWorktreeError as e:
        raise HTTPException(status_code=409, detail={"reason": "dirty_worktree", "message": str(e)})
    except NoCriteriaError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except CriterionDefinitionError as e:
        raise HTTPException(
            status_code=422,
            detail={"reason": "criterio mal definido", "message": str(e), "criteria": e.results},
        )
    except CriteriaFailedError as e:
        raise HTTPException(
            status_code=409,
            detail={"reason": "criteria_failed", "message": str(e), "criteria": e.results},
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


@router.post("/tickets/{ticket_id}/complete")
async def complete_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    if not isinstance(agent.id, int):
        raise HTTPException(status_code=403, detail="Human actors are not permitted to complete tickets")
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    current = await svc.get_ticket(db, ticket_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if current.status != "approved":
        raise HTTPException(status_code=422, detail="Ticket must be in 'approved' state before completing. Use /verify first.")
    try:
        ticket = await svc.complete(db, ticket_id, agent.id, idempotency_key=idem.key)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


_TRANSITION_RESERVED_TARGETS = {"done"}
_TRANSITION_RESERVED_FROM_IN_REVIEW = {"in_progress"}


@router.post("/tickets/{ticket_id}/transition")
async def transition_ticket(
    ticket_id: str,
    body: TransitionRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    if body.status in _TRANSITION_RESERVED_TARGETS:
        raise HTTPException(
            status_code=422,
            detail="Transition to 'done' is not allowed via /transition. Use /complete.",
        )
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    current = await svc.get_ticket(db, ticket_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if current.status == "in_review" and body.status in _TRANSITION_RESERVED_FROM_IN_REVIEW:
        raise HTTPException(
            status_code=422,
            detail="Transition in_review→in_progress is not allowed via /transition. Use /reject.",
        )
    actor_id, actor_sub = _resolve_actor(agent)
    try:
        ticket = await svc.transition_ticket(db, ticket_id, body.status, actor_id, actor_sub=actor_sub, idempotency_key=idem.key)
    except (DomainError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


@router.post("/tickets/{ticket_id}/reject")
async def reject_ticket(
    ticket_id: str,
    body: RejectRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    try:
        ticket = await svc.reject(db, ticket_id, agent.id, body.comment, idempotency_key=idem.key)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_ticket_dict(ticket))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


def _criterion_dict(c) -> dict:
    return {
        "id": c.id,
        "ticket_id": c.ticket_id,
        "description": c.description,
        "runner": c.runner,
        "target": c.target,
        "passed": c.passed,
        "output_digest": c.output_digest,
        "last_run_at": c.last_run_at,
    }


@router.get("/tickets/{ticket_id}/criteria")
async def get_ticket_criteria(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await db.execute(
        select(AcceptanceCriterion).where(AcceptanceCriterion.ticket_id == ticket_id)
    )
    return [_criterion_dict(c) for c in result.scalars().all()]


@router.post("/tickets/{ticket_id}/criteria", status_code=201)
async def create_ticket_criterion(
    ticket_id: str,
    body: CreateCriterionRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    """SCRUM-104: agregar un criterio — solo en todo/in_progress."""
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    actor_id, actor_sub = _resolve_actor(agent)
    try:
        criterion = await svc.create_criterion(
            db, ticket_id, actor_id, actor_sub, body.description, body.runner, body.target,
            idempotency_key=idem.key,
        )
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_criterion_dict(criterion))
    await idem.put(201, result)
    return JSONResponse(content=result, status_code=201)


@router.patch("/tickets/{ticket_id}/criteria/{criterion_id}")
async def edit_ticket_criterion(
    ticket_id: str,
    criterion_id: int,
    body: EditCriterionRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    idem: IdempotencyScope = Depends(idempotency_scope),
):
    """SCRUM-104: editar un criterio existente — solo en todo/in_progress."""
    cached = await idem.get()
    if cached is not None:
        status_code, body_data = cached
        return JSONResponse(content=body_data, status_code=status_code)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No fields to update")
    actor_id, actor_sub = _resolve_actor(agent)
    try:
        criterion = await svc.edit_criterion(db, ticket_id, criterion_id, actor_id, actor_sub, changes, idempotency_key=idem.key)
    except DomainError as e:
        raise HTTPException(status_code=422, detail=str(e))
    result = jsonable_encoder(_criterion_dict(criterion))
    await idem.put(200, result)
    return JSONResponse(content=result, status_code=200)


@router.get("/tickets/{ticket_id}/events")
async def get_ticket_events(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    result = await db.execute(
        select(Event)
        .where(Event.ticket_id == ticket_id)
        .order_by(asc(Event.created_at))
    )
    return [
        {
            "id": e.id,
            "type": e.type,
            "actor_id": e.actor_id if e.actor_id is not None else e.actor_sub,
            "ticket_id": e.ticket_id,
            "payload": e.payload,
            "created_at": e.created_at,
        }
        for e in result.scalars().all()
    ]


class SearchTicketsRequest(BaseModel):
    query: str
    top_n: int = 5


@router.get("/tickets/{ticket_id}/similar")
async def similar_tickets(
    ticket_id: str,
    top_n: int = Query(5, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    results = await find_similar_tickets(db, ticket_id, top_n)
    if results is None or (isinstance(results, list) and len(results) == 0):
        ticket = await svc.get_ticket(db, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")
    return results


@router.post("/tickets/{ticket_id}/suggest-estimate")
async def suggest_estimate_endpoint(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await svc.suggest_estimate(db, ticket_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return result


@router.post("/tickets/search")
async def search_tickets_endpoint(
    body: SearchTicketsRequest,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    if not body.query.strip():
        raise HTTPException(status_code=422, detail="query must not be empty")
    results = await ticket_search_svc.search_tickets(db, body.query, body.top_n)
    return {"results": results}


@router.get("/tickets/{ticket_id}/comments")
async def list_comments(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await db.execute(
        select(Comment)
        .where(Comment.ticket_id == ticket_id)
        .order_by(asc(Comment.created_at))
    )
    return [
        {
            "id": c.id,
            "ticket_id": c.ticket_id,
            "author_id": c.author_id,
            "body": c.body,
            "created_at": c.created_at,
        }
        for c in result.scalars().all()
    ]


@router.post("/tickets/{ticket_id}/comments", status_code=201)
async def create_comment(
    ticket_id: str,
    body: CreateCommentRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    comment = Comment(ticket_id=ticket_id, author_id=agent.id, body=body.body)
    db.add(comment)
    await db.commit()
    await db.refresh(comment)
    return {
        "id": comment.id,
        "ticket_id": comment.ticket_id,
        "author_id": comment.author_id,
        "body": comment.body,
        "created_at": comment.created_at,
    }
