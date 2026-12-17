"""Direct (non-HTTP) calls into app.usecases.sprint_report.generate_report."""
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import sprint_report

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "sprptd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE type = 'sprint.retrospective'")
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM sprints WHERE goal LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM boards WHERE name LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


def _make_board() -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO boards (name) VALUES (%s) RETURNING id", (f"{_PREFIX}-{uuid.uuid4().hex[:8]}",))
            bid = cur.fetchone()[0]
        conn.commit()
        return bid
    finally:
        conn.close()


def _make_sprint(board_id: int) -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, %s, 'active') RETURNING id",
                (board_id, f"{_PREFIX}-sprint"),
            )
            sid = cur.fetchone()[0]
        conn.commit()
        return sid
    finally:
        conn.close()


def _make_ticket(sprint_id, status="done", estimate="M", rework_count=0) -> str:
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tickets (id, type, title, sprint_id, status, estimate, rework_count) "
                "VALUES (%s, 'story', 't', %s, %s, %s, %s)",
                (tid, sprint_id, status, estimate, rework_count),
            )
        conn.commit()
    finally:
        conn.close()
    return tid


async def test_generate_report_sprint_not_found():
    async with AsyncSessionLocal() as db:
        result = await sprint_report.generate_report(db, 999999999)
    assert result is None


async def test_generate_report_computes_velocity_rework_and_blockers():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    _make_ticket(sid, status="done", estimate="M", rework_count=0)
    _make_ticket(sid, status="done", estimate="S", rework_count=2)
    _make_ticket(sid, status="blocked", estimate="L")

    with (
        patch("app.adapters.llm.generate", new=AsyncMock(return_value="A solid sprint.")),
        patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=[0.1] * 1536)),
    ):
        async with AsyncSessionLocal() as db:
            report = await sprint_report.generate_report(db, sid)

    assert report["sprint_id"] == sid
    assert report["velocity_points"] == 3 + 2  # M + S
    assert report["rework_rate"] == 0.5  # 1 of 2 done tickets reworked
    assert len(report["top_blockers"]) == 1
    assert report["ai_narrative"] == "A solid sprint."

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT goal_embedding IS NOT NULL FROM sprints WHERE id = %s", (sid,))
            assert cur.fetchone()[0] is True
            cur.execute(
                "SELECT payload FROM events WHERE type = 'sprint.retrospective' AND payload->>'sprint_id' = %s",
                (str(sid),),
            )
            assert cur.fetchone() is not None
    finally:
        conn.close()


async def test_generate_report_no_done_tickets_zero_rework_rate():
    board_id = _make_board()
    sid = _make_sprint(board_id)

    with (
        patch("app.adapters.llm.generate", new=AsyncMock(return_value="Quiet sprint.")),
        patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=[0.1] * 1536)),
    ):
        async with AsyncSessionLocal() as db:
            report = await sprint_report.generate_report(db, sid)

    assert report["velocity_points"] == 0
    assert report["rework_rate"] == 0.0
    assert report["top_blockers"] == []


async def test_generate_report_embedding_failure_is_swallowed():
    board_id = _make_board()
    sid = _make_sprint(board_id)

    with (
        patch("app.adapters.llm.generate", new=AsyncMock(return_value="Sprint done.")),
        patch("app.adapters.embeddings.get_embedding", new=AsyncMock(side_effect=RuntimeError("down"))),
    ):
        async with AsyncSessionLocal() as db:
            report = await sprint_report.generate_report(db, sid)

    assert report["sprint_id"] == sid

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT goal_embedding FROM sprints WHERE id = %s", (sid,))
            assert cur.fetchone()[0] is None
    finally:
        conn.close()
