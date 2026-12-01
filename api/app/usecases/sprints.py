from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AcceptanceCriterion, Sprint, Ticket

_ESTIMATE_WEIGHTS: dict[str, int] = {"XS": 1, "S": 2, "M": 3, "L": 5, "XL": 8}


async def _capacity_for_sprint(db: AsyncSession, sprint_id: int) -> int:
    result = await db.execute(
        select(Ticket.estimate).where(Ticket.sprint_id == sprint_id)
    )
    return sum(_ESTIMATE_WEIGHTS.get(row, 0) for row in result.scalars().all())


async def create_sprint(
    db: AsyncSession,
    board_id: int,
    name: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Sprint:
    sprint = Sprint(
        board_id=board_id,
        goal=name,
        starts_at=start_date,
        ends_at=end_date,
        status="planned",
        capacity_points=0,
    )
    db.add(sprint)
    await db.flush()
    sprint.capacity_points = await _capacity_for_sprint(db, sprint.id)
    await db.commit()
    await db.refresh(sprint)
    return sprint


async def get_sprint_summary(db: AsyncSession, sprint_id: int) -> dict | None:
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalar_one_or_none()
    if sprint is None:
        return None

    counts: dict[str, int] = {}
    for status in ("todo", "in_progress", "in_review", "done", "blocked"):
        cnt_result = await db.execute(
            select(func.count()).where(
                Ticket.sprint_id == sprint_id,
                Ticket.status == status,
            )
        )
        counts[status] = cnt_result.scalar() or 0

    total = sum(counts.values())
    return {
        "sprint_id": sprint.id,
        "goal": sprint.goal,
        "status": sprint.status,
        "total": total,
        "done": counts["done"],
        "in_progress": counts["in_progress"],
        "in_review": counts["in_review"],
        "todo": counts["todo"],
        "blocked": counts["blocked"],
    }


async def get_sprint_close_blockers(db: AsyncSession, sprint_id: int) -> list[str]:
    """Return ticket ids that prevent closing the sprint (non-done or unverified criteria)."""
    non_done_result = await db.execute(
        select(Ticket.id).where(
            Ticket.sprint_id == sprint_id,
            Ticket.status.not_in(["done", "cancelled"]),
        )
    )
    blockers = list(non_done_result.scalars().all())

    done_ids_result = await db.execute(
        select(Ticket.id).where(
            Ticket.sprint_id == sprint_id,
            Ticket.status == "done",
        )
    )
    for tid in done_ids_result.scalars().all():
        unverified = await db.execute(
            select(func.count()).where(
                AcceptanceCriterion.ticket_id == tid,
                or_(
                    AcceptanceCriterion.passed.is_(None),
                    AcceptanceCriterion.passed == False,  # noqa: E712
                ),
            )
        )
        if (unverified.scalar() or 0) > 0:
            blockers.append(tid)

    return blockers


async def get_sprint_metrics(db: AsyncSession, sprint_id: int) -> dict | None:
    result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = result.scalar_one_or_none()
    if sprint is None:
        return None

    active_result = await db.execute(
        select(func.count()).where(
            Ticket.sprint_id == sprint_id,
            Ticket.status == "in_progress",
        )
    )
    active_count = active_result.scalar() or 0

    budget_result = await db.execute(
        select(func.coalesce(func.sum(Ticket.token_cost_usd), 0)).where(
            Ticket.sprint_id == sprint_id
        )
    )
    consumed_budget = budget_result.scalar() or Decimal("0")

    return {
        "id": sprint.id,
        "board_id": sprint.board_id,
        "goal": sprint.goal,
        "starts_at": sprint.starts_at,
        "ends_at": sprint.ends_at,
        "status": sprint.status,
        "capacity_points": sprint.capacity_points,
        "budget_usd": sprint.budget_usd,
        "created_at": sprint.created_at,
        "active_ticket_count": active_count,
        "consumed_budget_usd": float(consumed_budget),
    }
