import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import event_bus, github_api, workspace
from app.domain.models import AcceptanceCriterion, Agent, Event, Sprint, Ticket, TicketDependency
from app.domain.rules import reject_rule, review_gate
from app.domain.state_machine import DomainError, StateMachine, TicketStatus
from app.usecases import agent_stats, audit, conflict_detector, webhook_dispatcher


async def _get_ticket_or_404(db: AsyncSession, ticket_id: str) -> Ticket:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise DomainError(f"Ticket {ticket_id} not found")
    return ticket


async def _write_event(
    db: AsyncSession,
    event_type: str,
    actor_id: int | None,
    ticket_id: str,
    payload: dict,
    actor_sub: str | None = None,
    idempotency_key: str | None = None,
) -> None:
    """Persist a domain event.

    *idempotency_key* should be the client-supplied ``Idempotency-Key`` header
    value so that the DB column stores the caller's key rather than an internal
    uuid.  When omitted a random uuid4 is used as a fallback.
    """
    event = Event(
        idempotency_key=idempotency_key or str(uuid.uuid4()),
        type=event_type,
        actor_id=actor_id,
        actor_sub=actor_sub,
        ticket_id=ticket_id,
        payload=payload,
    )
    db.add(event)


async def create_ticket(db: AsyncSession, data: dict) -> Ticket:
    board_id = data.pop("board_id", None)
    ticket = Ticket(**data)
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    if board_id is not None:
        await event_bus.publish_board_event(
            board_id, "ticket_created",
            {"ticket_id": ticket.id},
        )
    return ticket


async def suggest_estimate(db: AsyncSession, ticket_id: str) -> dict | None:
    """Return S/M/L heuristic based on files_touched count and dependency depth."""
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if ticket is None:
        return None

    n_files = len(ticket.files_touched or [])
    dep_result = await db.execute(
        select(TicketDependency).where(TicketDependency.ticket_id == ticket_id)
    )
    n_deps = len(dep_result.scalars().all())

    if n_files <= 2 and n_deps <= 1:
        estimate, reason = "S", f"{n_files} file(s), {n_deps} dep(s)"
    elif n_files > 5 or n_deps > 3:
        estimate, reason = "L", f"{n_files} file(s), {n_deps} dep(s) — large scope"
    else:
        estimate, reason = "M", f"{n_files} file(s), {n_deps} dep(s)"

    return {"estimate": estimate, "reason": reason}


async def list_tickets(db: AsyncSession, sprint_id: int | None = None) -> list[Ticket]:
    q = select(Ticket)
    if sprint_id is not None:
        q = q.where(Ticket.sprint_id == sprint_id)
    result = await db.execute(q.order_by(Ticket.created_at.desc()))
    return list(result.scalars().all())


async def transition_ticket(db: AsyncSession, ticket_id: str, new_status_str: str, actor_id: int | None, actor_sub: str | None = None, idempotency_key: str | None = None) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    try:
        new_status = TicketStatus(new_status_str)
    except ValueError:
        raise ValueError(f"Invalid status: {new_status_str}")
    StateMachine().transition(ticket, new_status, actor_id)
    await _write_event(db, "ticket.transitioned", actor_id, ticket_id, {"new_status": new_status_str}, actor_sub=actor_sub, idempotency_key=idempotency_key)
    await webhook_dispatcher.dispatch(
        db,
        "ticket.transitioned",
        {"ticket_id": ticket_id, "new_status": new_status_str, "actor_id": actor_id},
    )
    await db.refresh(ticket)
    return ticket


_TERMINAL_STATUSES = {"done", "cancelled"}
_CRITERIA_EDITABLE_STATUSES = {"todo", "in_progress"}


async def edit_ticket_fields(
    db: AsyncSession,
    ticket_id: str,
    actor_id: int | None,
    actor_sub: str | None,
    changes: dict,
    idempotency_key: str | None = None,
) -> Ticket:
    """SCRUM-104: Estimate/Assignee editables (humano o agente) en cualquier
    estado no terminal. Escribe un Event real, igual que las acciones de agentes."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.status in _TERMINAL_STATUSES:
        raise DomainError(f"Cannot edit a ticket in terminal state '{ticket.status}'")
    if changes.get("assignee_id") is not None:
        exists = await db.execute(select(Agent.id).where(Agent.id == changes["assignee_id"]))
        if exists.scalar_one_or_none() is None:
            raise DomainError(f"Agent {changes['assignee_id']} does not exist")
    for field in ("estimate", "assignee_id"):
        if field in changes:
            setattr(ticket, field, changes[field])
    await _write_event(db, "ticket.human_edited", actor_id, ticket_id, changes, actor_sub=actor_sub, idempotency_key=idempotency_key)
    # db.refresh() no autoflushea en este setup async — sin este flush explícito,
    # el SELECT de refresh pisa los setattr de arriba con los valores viejos (BUG
    # real encontrado al testear SCRUM-104: transition_ticket "funcionaba" solo
    # porque webhook_dispatcher.dispatch() corre una query de por medio que
    # flushea como efecto secundario).
    await db.flush()
    await db.refresh(ticket)
    return ticket


async def create_criterion(
    db: AsyncSession,
    ticket_id: str,
    actor_id: int | None,
    actor_sub: str | None,
    description: str,
    runner: str,
    target: str,
    idempotency_key: str | None = None,
) -> AcceptanceCriterion:
    """SCRUM-104: agregar un criterio de aceptación — solo en todo/in_progress,
    para no mover el objetivo a mitad de revisión."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.status not in _CRITERIA_EDITABLE_STATUSES:
        raise DomainError(
            f"Acceptance criteria are frozen once a ticket leaves todo/in_progress (current: '{ticket.status}')"
        )
    criterion = AcceptanceCriterion(ticket_id=ticket_id, description=description, runner=runner, target=target)
    db.add(criterion)
    await db.flush()
    await _write_event(
        db, "ticket.criteria_edited", actor_id, ticket_id,
        {"action": "created", "criterion_id": criterion.id, "description": description},
        actor_sub=actor_sub, idempotency_key=idempotency_key,
    )
    await db.refresh(criterion)
    return criterion


async def edit_criterion(
    db: AsyncSession,
    ticket_id: str,
    criterion_id: int,
    actor_id: int | None,
    actor_sub: str | None,
    changes: dict,
    idempotency_key: str | None = None,
) -> AcceptanceCriterion:
    """SCRUM-104: editar un criterio existente — solo en todo/in_progress."""
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.status not in _CRITERIA_EDITABLE_STATUSES:
        raise DomainError(
            f"Acceptance criteria are frozen once a ticket leaves todo/in_progress (current: '{ticket.status}')"
        )
    result = await db.execute(
        select(AcceptanceCriterion).where(
            AcceptanceCriterion.id == criterion_id, AcceptanceCriterion.ticket_id == ticket_id,
        )
    )
    criterion = result.scalar_one_or_none()
    if criterion is None:
        raise DomainError(f"Criterion {criterion_id} not found on ticket {ticket_id}")
    for field in ("description", "runner", "target"):
        if field in changes:
            setattr(criterion, field, changes[field])
    await _write_event(
        db, "ticket.criteria_edited", actor_id, ticket_id,
        {"action": "edited", "criterion_id": criterion_id, **changes},
        actor_sub=actor_sub, idempotency_key=idempotency_key,
    )
    await db.flush()
    await db.refresh(criterion)
    return criterion


async def get_ticket(db: AsyncSession, ticket_id: str) -> Ticket | None:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    return result.scalar_one_or_none()


async def claim(db: AsyncSession, ticket_id: str, actor_id: int, idempotency_key: str | None = None) -> Ticket:
    # SELECT … FOR UPDATE to prevent concurrent double-claim
    result = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id).with_for_update()
    )
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise DomainError(f"Ticket {ticket_id} not found")

    # Check that all depends_on tickets are done
    dep_result = await db.execute(
        select(TicketDependency).where(TicketDependency.ticket_id == ticket_id)
    )
    deps = list(dep_result.scalars().all())
    dep_ids = [d.depends_on_id for d in deps]
    if dep_ids:
        not_done_result = await db.execute(
            select(Ticket).where(
                Ticket.id.in_(dep_ids),
                Ticket.status != TicketStatus.done.value,
            )
        )
        not_done = list(not_done_result.scalars().all())
        if not_done:
            raise ValueError(f"Dependency {not_done[0].id} is not done")

    # Check conflicts against both in_progress and in_review tickets
    busy_result = await db.execute(
        select(Ticket).where(
            Ticket.status.in_([TicketStatus.in_progress.value, TicketStatus.in_review.value])
        )
    )
    busy_tickets = list(busy_result.scalars().all())

    files = ticket.files_touched or []
    conflicts = conflict_detector.detect_conflicts(files, busy_tickets)

    board_id = await _resolve_board_id(db, ticket)

    if conflicts:
        if board_id is not None:
            await event_bus.publish_board_event(
                board_id, "ticket_conflict",
                {"ticket_id": ticket_id, "actor_id": actor_id, "conflicts": conflicts},
            )
        raise ValueError(f"File conflict detected: {conflicts}")

    StateMachine().transition(ticket, TicketStatus.in_progress, actor_id)
    ticket.assignee_id = actor_id
    ticket.branch_name = workspace.branch_name_for(ticket_id, ticket.title)
    ticket.assigned_port = workspace.assign_port()
    workspace.create_worktree(ticket_id, ticket.branch_name)
    await _write_event(db, "ticket.claimed", actor_id, ticket_id, {"files_touched": files}, idempotency_key=idempotency_key)
    await agent_stats.record_action(db, actor_id, "claim", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "claimed", {"files_touched": files})
    await db.commit()
    await db.refresh(ticket)

    if board_id is not None:
        await event_bus.publish_board_event(
            board_id, "ticket_claimed",
            {"ticket_id": ticket_id, "actor_id": actor_id},
        )
    return ticket


async def _resolve_board_id(db: AsyncSession, ticket: Ticket) -> int | None:
    if ticket.sprint_id is None:
        return None
    result = await db.execute(select(Sprint).where(Sprint.id == ticket.sprint_id))
    sprint = result.scalar_one_or_none()
    return sprint.board_id if sprint else None


async def submit_review(db: AsyncSession, ticket_id: str, commit_sha: str, actor_id: int, idempotency_key: str | None = None) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    StateMachine().transition(ticket, TicketStatus.in_review, actor_id)
    ticket.commit_sha = commit_sha
    await _write_event(db, "ticket.submitted_review", actor_id, ticket_id, {"commit_sha": commit_sha}, idempotency_key=idempotency_key)
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "pending", "In review")
    return ticket


async def complete(db: AsyncSession, ticket_id: str, actor_id: int, idempotency_key: str | None = None) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    review_gate(ticket, actor_id)

    # Verificar que el commit verificado coincide con el commit actual del ticket
    from sqlalchemy import select as _select
    from app.domain.models import AcceptanceCriterion
    ac_result = await db.execute(
        _select(AcceptanceCriterion).where(AcceptanceCriterion.ticket_id == ticket_id)
    )
    criteria = list(ac_result.scalars().all())
    if criteria:
        mismatched = [
            c for c in criteria
            if not c.passed or c.commit_sha_verified != ticket.commit_sha
        ]
        if mismatched:
            raise DomainError(
                "Ticket has unverified or stale criteria — run /verify first on current commit"
            )

    StateMachine().transition(ticket, TicketStatus.done, actor_id)
    workspace.release_port(ticket.assigned_port)
    ticket.assigned_port = None
    workspace.cleanup_worktree(ticket_id)
    await _write_event(db, "ticket.completed", actor_id, ticket_id, {}, idempotency_key=idempotency_key)
    await agent_stats.record_action(db, actor_id, "complete", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "completed")
    commit_sha = ticket.commit_sha or ""
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "success", "Completed")
    return ticket


async def verify(db: AsyncSession, ticket_id: str, actor_id: int, idempotency_key: str | None = None, worktree_path: str | None = None) -> Ticket:
    from app.usecases.verification import (
        WorktreeUnavailableError,
        ensure_worktree_matches_commit,
        raise_for_results,
        run_criteria,
    )

    ticket = await _get_ticket_or_404(db, ticket_id)
    review_gate(ticket, actor_id)
    commit_sha = ticket.commit_sha or ""

    # Nunca aprobar sin ejecutar: sin worktree no hay verificación posible.
    if not worktree_path:
        raise WorktreeUnavailableError("worktree no disponible")

    # Sin esto, @dev podría seguir editando después de submit_review y /verify
    # aprobaría código distinto del revisado. Se comprueba antes de ejecutar nada.
    ensure_worktree_matches_commit(worktree_path, ticket.commit_sha)

    results = await run_criteria(db, ticket_id, commit_sha, actor_id, worktree_path)
    # Confirmar los resultados ANTES de decidir el desenlace: si un criterio falla,
    # passed=False y output_digest tienen que quedar guardados igual.
    await db.commit()
    raise_for_results(results)

    StateMachine().transition(ticket, TicketStatus.approved, actor_id)
    await _write_event(db, "ticket.verified", actor_id, ticket_id, {}, idempotency_key=idempotency_key)
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def reject(db: AsyncSession, ticket_id: str, actor_id: int, comment: str, idempotency_key: str | None = None) -> Ticket:
    ticket = await _get_ticket_or_404(db, ticket_id)
    if ticket.status != TicketStatus.in_review.value:
        raise DomainError("reject is only valid from in_review state")
    auto_blocked = False
    try:
        reject_rule(ticket)
        StateMachine().transition(ticket, TicketStatus.in_progress, actor_id)
    except DomainError:
        auto_blocked = True

    commit_sha = ticket.commit_sha or ""
    await _write_event(db, "ticket.rejected", actor_id, ticket_id, {"comment": comment, "auto_blocked": auto_blocked}, idempotency_key=idempotency_key)
    await agent_stats.record_action(db, actor_id, "reject", ticket_id)
    await audit.record(db, actor_id, "ticket", ticket_id, "rejected", {"comment": comment})
    await db.commit()
    await db.refresh(ticket)
    await github_api.post_commit_status(commit_sha, "failure", "Rejected – rework needed")
    return ticket
