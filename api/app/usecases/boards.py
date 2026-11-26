from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Board


async def create_board(db: AsyncSession, name: str, goal: str | None = None) -> Board:
    board = Board(name=name)
    db.add(board)
    await db.commit()
    await db.refresh(board)
    return board


async def list_boards(db: AsyncSession) -> list[Board]:
    result = await db.execute(select(Board).order_by(Board.created_at.desc()))
    return list(result.scalars().all())
