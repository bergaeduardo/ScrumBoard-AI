import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.collision import CollisionDetector
from app.domain.models import Event, Ticket
from app.domain.rules import reject_rule, review_gate
from app.domain.state_machine import DomainError, StateMachine, TicketStatus
from app.adapters import github_api
from app.usecases import agent_stats, audit, webhook_dispatcher


async def _get_ticket_or_404(db: AsyncSession, ticket_id: str) -> Ticket:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise DomainError(f"Ticket {ticket_id} not found")
    return ticket


async def _write_event(db: AsyncSession, event_type: str, actor_id: int, ticket_id: str, payload: dict) -> None:
    event = Event(
        idempotency_key=str(uuid.uuid4()),
        type=event_type,
        actor_id=actor_id,
        ticket_id=ticket_id,
        payload=payload,
    )
    db.add(event)


async def create_ticket(db: AsyncSession, data: dict) -> Ticket:
    ticket = Ticket(**data)
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def list_tickets(db: AsyncSession, sprint_id: int | None = None) -> list[Ticket]:
    q = select(Ticket)
    if sprint_id is not None:
        q = q.where(Ticket.sprint_id == sprint_id)
    result = await db.execute(q.order_by(Ticket.created_at.desc()))
    return list(result.scalars().all())


async def transition_ticket(db: AsyncSession, ticket_id: str, new_status_str: str, actor_id: int) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    try:
        new_status = TicketStatus(new_status_str)
    except ValueError:
        raise ValueError(f"Invalid status: {new_status_str}")
    StateMachine().transition(ticket, new_status, actor_id)
    await _write_event(db, "ticket.transitioned", actor_id, ticket_id, {"new_status": new_status_str})
    await webhook_dispatcher.dispatch(
        db,
        "ticket.transitioned",
        {"ticket_id": ticket_id, "new_status": new_status_str, "actor_id": actor_id},
    )
    await db.refresh(ticket)
    return ticket


async def get_ticket(db: AsyncSession, ticket_id: str) -> Ticket | None:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    return result.scalar_one_or_none()


async def claim(db: AsyncSession, ticket_id: str, actor_id: int) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)

    in_progress = await db.execute(
        select(Ticket).where(Ticket.status == TicketStatus.in_progress.value)
    )
    in_progress_tickets = list(in_progress.scalars().all())

    files = ticket.files_touched or []
    overlaps = CollisionDetector().detect(files, in_progress_tickets)
    if overlaps:
        raise ValueError(f"File collision detected: {overlaps}")

    StateMachine().transition(ticket, TicketStatus.in_progress, actor_id)
    ticket.assignee_id = actor_id
    await _write_event(db, "ticket.claimed", actor_id, ticket_id, {"files_touched": files})
    await agent_stats.record_action(db, actor_id, "claim", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "claimed", {"files_touched": files})
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def submit_review(db: AsyncSession, ticket_id: str, commit_sha: str, actor_id: int) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    StateMachine().transition(ticket, TicketStatus.in_review, actor_id)
    ticket.commit_sha = commit_sha
    await _write_event(db, "ticket.submitted_review", actor_id, ticket_id, {"commit_sha": commit_sha})
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "pending", "In review")
    return ticket


async def complete(db: AsyncSession, ticket_id: str, actor_id: int) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    review_gate(ticket, actor_id)
    StateMachine().transition(ticket, TicketStatus.done, actor_id)
    await _write_event(db, "ticket.completed", actor_id, ticket_id, {})
    await agent_stats.record_action(db, actor_id, "complete", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "completed")
    commit_sha = ticket.commit_sha or ""
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "success", "Completed")
    return ticket


async def reject(db: AsyncSession, ticket_id: str, actor_id: int, comment: str) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    auto_blocked = False
    try:
        reject_rule(ticket)
        StateMachine().transition(ticket, TicketStatus.in_progress, actor_id)
    except DomainError:
        auto_blocked = True

    commit_sha = ticket.commit_sha or ""
    await _write_event(db, "ticket.rejected", actor_id, ticket_id, {"comment": comment, "auto_blocked": auto_blocked})
    await agent_stats.record_action(db, actor_id, "reject", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "rejected", {"comment": comment})
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "failure", "Rejected – rework needed")
    return ticket
