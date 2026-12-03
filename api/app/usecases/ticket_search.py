import logging

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import embeddings as embed_adapter
from app.domain.models import Ticket

logger = logging.getLogger(__name__)


def _cosine(a, b) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    n_a, n_b = np.linalg.norm(va), np.linalg.norm(vb)
    if n_a == 0.0 or n_b == 0.0:
        return 0.0
    return float(np.dot(va, vb) / (n_a * n_b))


async def _sql_search(db: AsyncSession, query: str, top_n: int) -> list[dict]:
    terms = [t.strip() for t in query.split() if t.strip()]
    conditions = [
        or_(Ticket.title.ilike(f"%{term}%"), Ticket.body.ilike(f"%{term}%"))
        for term in terms
    ]
    stmt = select(Ticket)
    for cond in conditions:
        stmt = stmt.where(cond)
    result = await db.execute(stmt.limit(top_n))
    return [
        {"ticket_id": t.id, "title": t.title, "status": t.status, "similarity_score": 1.0}
        for t in result.scalars().all()
    ]


async def search_tickets(db: AsyncSession, query: str, top_n: int = 5) -> list[dict]:
    try:
        query_vec = await embed_adapter.get_embedding(query)
    except Exception:
        logger.warning("Embedding service unavailable — falling back to SQL search")
        return await _sql_search(db, query, top_n)

    result = await db.execute(select(Ticket).where(Ticket.embedding.is_not(None)))
    tickets = result.scalars().all()
    if not tickets:
        return await _sql_search(db, query, top_n)

    scored = []
    for t in tickets:
        score = _cosine(query_vec, list(t.embedding))
        scored.append({
            "ticket_id": t.id,
            "title": t.title,
            "status": t.status,
            "similarity_score": round(score, 6),
        })
    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:top_n]


async def find_similar_tickets(db: AsyncSession, ticket_id: str, top_n: int = 5) -> list[dict]:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    source = result.scalar_one_or_none()
    if source is None:
        return []

    if source.embedding is None:
        try:
            vec = await embed_adapter.get_embedding(f"{source.title} {source.body or ''}")
            source.embedding = vec
            await db.commit()
        except Exception:
            logger.warning("Embedding unavailable for ticket %s", ticket_id)
            return []

    all_result = await db.execute(
        select(Ticket).where(Ticket.embedding.is_not(None), Ticket.id != ticket_id)
    )
    candidates = all_result.scalars().all()

    scored = []
    for t in candidates:
        score = _cosine(list(source.embedding), list(t.embedding))
        scored.append({"id": t.id, "title": t.title, "status": t.status, "score": round(score, 6)})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_n]
