"""Direct (non-HTTP) calls into app.usecases.boards."""
import uuid

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import boards

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "bdd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM boards WHERE name LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


async def test_create_board_persists_and_returns_row():
    name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        board = await boards.create_board(db, name)
    assert board.id is not None
    assert board.name == name


async def test_list_boards_returns_newest_first():
    name_a = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    name_b = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        await boards.create_board(db, name_a)
        await boards.create_board(db, name_b)
        result = await boards.list_boards(db)

    own_names_in_order = [b.name for b in result if b.name in (name_a, name_b)]
    assert own_names_in_order == [name_b, name_a]
