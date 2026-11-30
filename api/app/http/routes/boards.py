import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Board, Sprint, Ticket
from app.domain.state_machine import TicketStatus
from app.http.middleware.auth import require_auth
from app.usecases import conflict_detector
from app.usecases.boards import create_board, list_boards

router = APIRouter()


class CreateBoardRequest(BaseModel):
    name: str
    goal: str | None = None


@router.post("/boards", status_code=201)
async def create_board_endpoint(
    body: CreateBoardRequest,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    board = await create_board(db, body.name, body.goal)
    return {"id": board.id, "name": board.name, "created_at": board.created_at}


@router.get("/boards/{board_id}/conflicts")
async def get_conflict_report(
    board_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    sprints_result = await db.execute(select(Sprint).where(Sprint.board_id == board_id))
    sprint_ids = [s.id for s in sprints_result.scalars().all()]

    if not sprint_ids:
        return []

    in_progress_result = await db.execute(
        select(Ticket).where(
            Ticket.sprint_id.in_(sprint_ids),
            Ticket.status == TicketStatus.in_progress.value,
        )
    )
    in_progress = list(in_progress_result.scalars().all())

    conflict_pairs = []
    seen = set()
    for i, t in enumerate(in_progress):
        conflicts = conflict_detector.detect_conflicts(t.files_touched or [], in_progress[i + 1:])
        for c in conflicts:
            pair = tuple(sorted([t.id, c["blocking_ticket_id"]]))
            if pair not in seen:
                seen.add(pair)
                conflict_pairs.append({
                    "ticket_a": pair[0],
                    "ticket_b": pair[1],
                    "overlapping_paths": c["overlapping_paths"],
                })

    return conflict_pairs


@router.get("/boards/{board_id}/export.csv")
async def export_board_csv(
    board_id: int,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    sprint_result = await db.execute(
        select(Sprint).where(Sprint.board_id == board_id, Sprint.status == "active")
    )
    sprint = sprint_result.scalar_one_or_none()
    if sprint is None:
        raise HTTPException(status_code=404, detail="No active sprint for this board")

    tickets_result = await db.execute(
        select(Ticket).where(Ticket.sprint_id == sprint.id)
    )
    tickets = tickets_result.scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "title", "type", "status", "estimate", "assignee_id", "rework_count"])
    for t in tickets:
        writer.writerow([t.id, t.title, t.type, t.status, t.estimate, t.assignee_id, t.rework_count])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.read()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=board_{board_id}.csv"},
    )


@router.get("/boards")
async def list_boards_endpoint(
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    boards = await list_boards(db)
    return [{"id": b.id, "name": b.name, "created_at": b.created_at} for b in boards]
