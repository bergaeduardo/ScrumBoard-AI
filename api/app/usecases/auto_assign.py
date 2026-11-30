import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Agent, AgentAction, Ticket


def _cosine(a, b) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    n_a, n_b = np.linalg.norm(va), np.linalg.norm(vb)
    if n_a == 0.0 or n_b == 0.0:
        return 0.0
    return float(np.dot(va, vb) / (n_a * n_b))


def _success_rate(counts: dict) -> float:
    completed = counts.get("complete", 0)
    rejected = counts.get("reject", 0)
    total = completed + rejected
    return completed / total if total > 0 else 0.5


async def auto_assign(db: AsyncSession, ticket_id: str) -> dict:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} not found")

    if ticket.assignee_id is not None:
        return {"conflict": True, "assignee_id": ticket.assignee_id}

    agents_result = await db.execute(select(Agent))
    agents = list(agents_result.scalars().all())
    if not agents:
        return {"no_agents": True}

    ticket_vec = list(ticket.embedding) if ticket.embedding is not None else None

    best_agent_id = None
    best_score = -1.0

    for agent in agents:
        actions_result = await db.execute(
            select(AgentAction).where(AgentAction.agent_id == agent.id)
        )
        actions = list(actions_result.scalars().all())

        counts: dict = {}
        for a in actions:
            counts[a.action] = counts.get(a.action, 0) + 1

        success = _success_rate(counts)

        # Compute semantic similarity from completed ticket embeddings
        completed_ids = [a.ticket_id for a in actions if a.action == "complete"]
        similarity = 0.0
        if ticket_vec is not None and completed_ids:
            tickets_result = await db.execute(
                select(Ticket).where(
                    Ticket.id.in_(completed_ids),
                    Ticket.embedding.is_not(None),
                )
            )
            past_tickets = list(tickets_result.scalars().all())
            if past_tickets:
                vecs = [list(t.embedding) for t in past_tickets]
                centroid = np.mean(vecs, axis=0)
                similarity = _cosine(ticket_vec, centroid)
        elif ticket_vec is None:
            similarity = 0.5  # no embedding — neutral

        # Capability boost: +0.1 per matching skill tag
        required_skills = ticket.required_skills or []
        agent_skills = agent.capabilities or []
        matches = len(set(required_skills) & set(agent_skills))
        capability_boost = matches * 0.1

        score = 0.6 * similarity + 0.4 * success + capability_boost

        if score > best_score:
            best_score = score
            best_agent_id = agent.id
            best_similarity = similarity

    if best_agent_id is None or (ticket_vec is not None and best_similarity < 0.5):
        return {"no_match": True}

    ticket.assignee_id = best_agent_id
    await db.commit()
    await db.refresh(ticket)
    return {"agent_id": best_agent_id, "score": round(best_score, 6)}
