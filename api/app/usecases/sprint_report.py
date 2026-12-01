import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import embeddings as embed_adapter
from app.adapters import llm
from app.domain.models import Event, Sprint, Ticket

logger = logging.getLogger(__name__)

_ESTIMATE_POINTS: dict[str, int] = {"XS": 1, "S": 2, "M": 3, "L": 5, "XL": 8}


async def generate_report(db: AsyncSession, sprint_id: int) -> dict | None:
    sprint_result = await db.execute(select(Sprint).where(Sprint.id == sprint_id))
    sprint = sprint_result.scalar_one_or_none()
    if sprint is None:
        return None

    tickets_result = await db.execute(select(Ticket).where(Ticket.sprint_id == sprint_id))
    tickets = list(tickets_result.scalars().all())

    done_tickets = [t for t in tickets if t.status == "done"]
    blocked_tickets = [t for t in tickets if t.status == "blocked"]
    reworked = [t for t in done_tickets if (t.rework_count or 0) > 0]

    velocity_points = sum(_ESTIMATE_POINTS.get(t.estimate or "", 0) for t in done_tickets)
    rework_rate = round(len(reworked) / len(done_tickets), 4) if done_tickets else 0.0
    top_blockers = [t.title for t in blocked_tickets[:5]]

    prompt = (
        f"Sprint goal: {sprint.goal or 'N/A'}\n"
        f"Velocity: {velocity_points} points completed ({len(done_tickets)} tickets done)\n"
        f"Rework rate: {rework_rate:.0%} of done tickets required rework\n"
        f"Blocked tickets: {', '.join(top_blockers) if top_blockers else 'none'}\n\n"
        "Write a concise 2-3 sentence sprint retrospective narrative for the team."
    )
    ai_narrative = await llm.generate(prompt, max_tokens=256)

    report = {
        "sprint_id": sprint_id,
        "velocity_points": velocity_points,
        "rework_rate": rework_rate,
        "top_blockers": top_blockers,
        "ai_narrative": ai_narrative,
    }

    event = Event(
        idempotency_key=str(uuid.uuid4()),
        type="sprint.retrospective",
        actor_id=None,
        ticket_id=None,
        payload=report,
    )
    db.add(event)

    # Store retrospective embedding in sprint.goal_embedding for future planning similarity
    try:
        learning_text = (
            f"Sprint goal: {sprint.goal or 'N/A'}. "
            f"Velocity: {velocity_points}pts. Rework rate: {rework_rate:.0%}. "
            f"{ai_narrative}"
        )
        embedding = await embed_adapter.get_embedding(learning_text)
        sprint.goal_embedding = embedding
    except Exception:
        logger.warning("Could not embed retrospective for sprint %s — skipping pgvector storage", sprint_id)

    await db.commit()

    return report
