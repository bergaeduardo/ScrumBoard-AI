import uuid

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AcceptanceCriterion, Event, Ticket

_IMPORTABLE = {"id", "sprint_id", "type", "title", "body", "estimate", "files_touched"}


class ImportExportService:
    async def import_ticket(self, db: AsyncSession, yaml_str: str, actor_id: int) -> Ticket:
        data = yaml.safe_load(yaml_str)
        criteria_data = data.pop("acceptance_criteria", [])
        ticket_data = {k: v for k, v in data.items() if k in _IMPORTABLE}

        ticket = Ticket(**ticket_data)
        db.add(ticket)
        await db.flush()  # write ticket row so FK constraint is satisfied

        for ac in criteria_data:
            db.add(AcceptanceCriterion(ticket_id=ticket.id, **ac))

        db.add(Event(
            idempotency_key=str(uuid.uuid4()),
            type="ticket.imported",
            actor_id=actor_id,
            ticket_id=ticket.id,
            payload={"source": "yaml_import"},
        ))

        await db.commit()
        await db.refresh(ticket)
        return ticket

    async def export_ticket(self, db: AsyncSession, ticket_id: str) -> dict | None:
        result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
        ticket = result.scalar_one_or_none()
        if ticket is None:
            return None

        ac_result = await db.execute(
            select(AcceptanceCriterion).where(AcceptanceCriterion.ticket_id == ticket_id)
        )
        criteria = list(ac_result.scalars().all())

        data: dict = {
            "id": ticket.id,
            "sprint_id": ticket.sprint_id,
            "type": ticket.type,
            "title": ticket.title,
            "body": ticket.body,
            "estimate": ticket.estimate,
            "assignee_id": ticket.assignee_id,
            "files_touched": ticket.files_touched or [],
        }

        if criteria:
            data["acceptance_criteria"] = [
                {"description": ac.description, "runner": ac.runner, "target": ac.target}
                for ac in criteria
            ]

        return data
