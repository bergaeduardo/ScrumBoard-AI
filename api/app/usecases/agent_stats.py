from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Agent, AgentAction


async def record_action(db: AsyncSession, agent_id: int, action: str, ticket_id: str) -> None:
    db.add(AgentAction(agent_id=agent_id, action=action, ticket_id=ticket_id))
    await db.flush()


async def get_stats(db: AsyncSession, agent_id: int) -> dict | None:
    agent_result = await db.execute(select(Agent).where(Agent.id == agent_id))
    if agent_result.scalar_one_or_none() is None:
        return None

    rows = await db.execute(
        select(AgentAction.action, func.count().label("n"))
        .where(AgentAction.agent_id == agent_id)
        .group_by(AgentAction.action)
    )
    counts = {row.action: row.n for row in rows}

    claim_times_result = await db.execute(
        select(AgentAction.ticket_id, AgentAction.occurred_at)
        .where(AgentAction.agent_id == agent_id, AgentAction.action == "claim")
    )
    complete_times_result = await db.execute(
        select(AgentAction.ticket_id, AgentAction.occurred_at)
        .where(AgentAction.agent_id == agent_id, AgentAction.action == "complete")
    )
    claim_map = {r.ticket_id: r.occurred_at for r in claim_times_result}
    complete_map = {r.ticket_id: r.occurred_at for r in complete_times_result}

    durations = []
    for tid, completed_at in complete_map.items():
        if tid in claim_map:
            delta = (completed_at - claim_map[tid]).total_seconds()
            if delta >= 0:
                durations.append(delta)

    avg_seconds = round(sum(durations) / len(durations), 1) if durations else None

    return {
        "agent_id": agent_id,
        "claimed": counts.get("claim", 0),
        "completed": counts.get("complete", 0),
        "rejected": counts.get("reject", 0),
        "avg_seconds_to_complete": avg_seconds,
    }
