import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import embeddings as embed_adapter
from app.domain.models import Ticket


def _cosine(a, b) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    n_a, n_b = np.linalg.norm(va), np.linalg.norm(vb)
    if n_a == 0.0 or n_b == 0.0:
        return 0.0
    return float(np.dot(va, vb) / (n_a * n_b))


async def search_tickets(db: AsyncSession, query: str, top_n: int = 5) -> list[dict]:
    query_vec = await embed_adapter.get_embedding(query)
    result = await db.execute(select(Ticket).where(Ticket.embedding.is_not(None)))
    tickets = result.scalars().all()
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
