from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.http.middleware.auth import require_auth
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


@router.get("/boards")
async def list_boards_endpoint(
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
):
    boards = await list_boards(db)
    return [{"id": b.id, "name": b.name, "created_at": b.created_at} for b in boards]
