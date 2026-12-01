from collections import deque

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Sprint, Ticket, TicketDependency

_ESTIMATE_POINTS: dict[str, int] = {"XS": 1, "S": 2, "M": 3, "L": 5, "XL": 8}


def _cosine(a: list[float], b: list[float]) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    norm_a, norm_b = np.linalg.norm(va), np.linalg.norm(vb)
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(va, vb) / (norm_a * norm_b))


async def suggest_tickets(
    db: AsyncSession,
    sprint_id: int,
    top_n: int = 5,
) -> list[dict] | None:
    sprint_result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = sprint_result.scalar_one_or_none()
    if sprint is None:
        return None

    if sprint.goal_embedding is None:
        return []

    tickets_result = await db.execute(
        select(Ticket).where(
            Ticket.sprint_id.is_(None),
            Ticket.embedding.is_not(None),
        )
    )
    tickets = tickets_result.scalars().all()

    scored = []
    for t in tickets:
        score = _cosine(list(sprint.goal_embedding), list(t.embedding))
        scored.append(
            {
                "ticket_id": t.id,
                "title": t.title,
                "similarity_score": round(score, 6),
                "estimated_points": _ESTIMATE_POINTS.get(t.estimate or "", 0),
            }
        )

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:top_n]


async def find_related_tickets(
    db: AsyncSession,
    ticket_id: str,
    threshold: float = 0.80,
    top_n: int = 10,
) -> list[dict] | None:
    ticket_result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = ticket_result.scalar_one_or_none()
    if ticket is None:
        return None

    if ticket.embedding is None:
        return []

    others_result = await db.execute(
        select(Ticket).where(
            Ticket.id != ticket_id,
            Ticket.embedding.is_not(None),
        )
    )
    others = others_result.scalars().all()

    related = []
    for other in others:
        score = _cosine(list(ticket.embedding), list(other.embedding))
        if score >= threshold:
            related.append(
                {
                    "ticket_id": other.id,
                    "title": other.title,
                    "similarity_score": round(score, 6),
                    "estimated_points": _ESTIMATE_POINTS.get(other.estimate or "", 0),
                }
            )

    related.sort(key=lambda x: x["similarity_score"], reverse=True)
    return related[:top_n]


async def plan_sprint(
    db: AsyncSession,
    board_id: int,
    capacity_points: int,
) -> dict:
    """Topological sort of todo backlog tickets by depends_on DAG, greedy fit to capacity."""
    done_result = await db.execute(select(Ticket.id).where(Ticket.status == "done"))
    done_ids: set[str] = set(done_result.scalars().all())

    todo_result = await db.execute(
        select(Ticket).where(Ticket.status == "todo", Ticket.sprint_id.is_(None))
    )
    ticket_map: dict[str, Ticket] = {t.id: t for t in todo_result.scalars().all()}

    dep_result = await db.execute(
        select(TicketDependency).where(
            TicketDependency.ticket_id.in_(list(ticket_map.keys()))
        )
    )
    depends: dict[str, list[str]] = {tid: [] for tid in ticket_map}
    for d in dep_result.scalars().all():
        depends[d.ticket_id].append(d.depends_on_id)

    eligible = [
        tid for tid, dep_ids in depends.items()
        if all(dep_id in done_ids for dep_id in dep_ids)
    ]
    eligible_set = set(eligible)

    in_degree: dict[str, int] = {tid: 0 for tid in eligible}
    successors: dict[str, list[str]] = {tid: [] for tid in eligible}
    for tid in eligible:
        for dep_id in depends[tid]:
            if dep_id in eligible_set:
                in_degree[tid] += 1
                successors[dep_id].append(tid)

    queue: deque[str] = deque(tid for tid in eligible if in_degree[tid] == 0)
    topo_order: list[str] = []
    while queue:
        tid = queue.popleft()
        topo_order.append(tid)
        for succ in successors[tid]:
            in_degree[succ] -= 1
            if in_degree[succ] == 0:
                queue.append(succ)

    proposed, unscheduled = [], []
    total_points = 0
    for tid in topo_order:
        ticket = ticket_map[tid]
        pts = _ESTIMATE_POINTS.get(ticket.estimate or "", 0)
        entry = {
            "ticket_id": tid,
            "title": ticket.title,
            "estimate": ticket.estimate,
            "points": pts,
            "depends_on": depends[tid],
        }
        if total_points + pts <= capacity_points:
            proposed.append(entry)
            total_points += pts
        else:
            unscheduled.append(entry)

    return {
        "proposed_tickets": proposed,
        "total_points": total_points,
        "capacity_points": capacity_points,
        "unscheduled": unscheduled,
    }
