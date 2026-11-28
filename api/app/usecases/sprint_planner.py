import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Sprint, Ticket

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
