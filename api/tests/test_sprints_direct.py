"""Direct (non-HTTP) calls into app.usecases.sprints."""
import uuid

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import sprints

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "sprd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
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


def _make_sprint(board_id: int, status="active") -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sprints (board_id, goal, status) VALUES (%s, %s, %s) RETURNING id",
                (board_id, f"{_PREFIX}-sprint", status),
            )
            sid = cur.fetchone()[0]
        conn.commit()
        return sid
    finally:
        conn.close()


def _make_ticket(sprint_id, estimate="S", token_cost_usd=None) -> str:
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tickets (id, type, title, sprint_id, estimate, token_cost_usd) VALUES (%s, 'story', 't', %s, %s, %s)",
                (tid, sprint_id, estimate, token_cost_usd),
            )
        conn.commit()
    finally:
        conn.close()
    return tid


# ── create_sprint ────────────────────────────────────────────────────────────

async def test_create_sprint_computes_capacity_from_existing_tickets():
    board_id = _make_board()
    async with AsyncSessionLocal() as db:
        sprint = await sprints.create_sprint(db, board_id, f"{_PREFIX}-new")
    assert sprint.board_id == board_id
    assert sprint.capacity_points == 0
    assert sprint.status == "planned"


# ── get_sprint_summary ───────────────────────────────────────────────────────

async def test_get_sprint_summary_not_found():
    async with AsyncSessionLocal() as db:
        result = await sprints.get_sprint_summary(db, 999999999)
    assert result is None


async def test_get_sprint_summary_counts_statuses():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    _make_ticket(sid)
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE tickets SET status = 'done' WHERE sprint_id = %s", (sid,))
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        summary = await sprints.get_sprint_summary(db, sid)

    assert summary["sprint_id"] == sid
    assert summary["done"] == 1
    assert summary["total"] == 1


# ── get_sprint_close_blockers ────────────────────────────────────────────────

async def test_get_sprint_close_blockers_includes_non_done_tickets():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    tid = _make_ticket(sid)  # status defaults to todo

    async with AsyncSessionLocal() as db:
        blockers = await sprints.get_sprint_close_blockers(db, sid)

    assert tid in blockers


async def test_get_sprint_close_blockers_includes_done_with_failed_criteria():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    tid = _make_ticket(sid)
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE tickets SET status = 'done' WHERE id = %s", (tid,))
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target, passed) VALUES (%s, 'd', 'pytest', 't', false)",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        blockers = await sprints.get_sprint_close_blockers(db, sid)

    assert tid in blockers


async def test_get_sprint_close_blockers_empty_when_all_verified():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    tid = _make_ticket(sid)
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE tickets SET status = 'done' WHERE id = %s", (tid,))
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target, passed) VALUES (%s, 'd', 'pytest', 't', true)",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        blockers = await sprints.get_sprint_close_blockers(db, sid)

    assert tid not in blockers


# ── get_sprint_metrics ───────────────────────────────────────────────────────

async def test_get_sprint_metrics_not_found():
    async with AsyncSessionLocal() as db:
        result = await sprints.get_sprint_metrics(db, 999999999)
    assert result is None


async def test_get_sprint_metrics_computes_active_count_and_budget():
    board_id = _make_board()
    sid = _make_sprint(board_id)
    t1 = _make_ticket(sid, token_cost_usd="1.50")
    _make_ticket(sid, token_cost_usd="2.25")
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE tickets SET status = 'in_progress' WHERE id = %s", (t1,))
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        metrics = await sprints.get_sprint_metrics(db, sid)

    assert metrics["id"] == sid
    assert metrics["active_ticket_count"] == 1
    assert abs(metrics["consumed_budget_usd"] - 3.75) < 1e-6
