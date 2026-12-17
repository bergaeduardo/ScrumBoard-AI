"""Direct (non-HTTP) calls into app.usecases.sprint_planner — the HTTP-routed
test_sprint_planner.py / test_sprint_planner_dag.py already assert the same
behaviors end-to-end; these call the usecase functions directly against a
real DB session."""
import uuid

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import sprint_planner

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "spld-tst"
_DIM = 1536
_E1 = [1.0] + [0.0] * (_DIM - 1)
_E2 = [0.9, 0.1] + [0.0] * (_DIM - 2)
_E3 = [0.0, 1.0] + [0.0] * (_DIM - 2)


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ticket_dependencies WHERE ticket_id LIKE %s OR depends_on_id LIKE %s", (f"{_PREFIX}-%", f"{_PREFIX}-%"))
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
            cur.execute(
                "INSERT INTO boards (name) VALUES (%s) RETURNING id",
                (f"{_PREFIX}-{uuid.uuid4().hex[:8]}",),
            )
            board_id = cur.fetchone()[0]
        conn.commit()
        return board_id
    finally:
        conn.close()


def _make_sprint(goal_embedding=None) -> int:
    board_id = _make_board()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            if goal_embedding is not None:
                cur.execute(
                    "INSERT INTO sprints (board_id, goal, status, goal_embedding) VALUES (%s, %s, 'planned', %s::vector) RETURNING id",
                    (board_id, f"{_PREFIX}-sprint", str(goal_embedding)),
                )
            else:
                cur.execute(
                    "INSERT INTO sprints (board_id, goal, status) VALUES (%s, %s, 'planned') RETURNING id",
                    (board_id, f"{_PREFIX}-sprint"),
                )
            sid = cur.fetchone()[0]
        conn.commit()
        return sid
    finally:
        conn.close()


def _make_ticket(embedding=None, sprint_id=None, estimate=None, status="todo") -> str:
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            if embedding is not None:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, sprint_id, estimate, status, embedding) "
                    "VALUES (%s, 'story', 'ticket', %s, %s, %s, %s::vector)",
                    (tid, sprint_id, estimate, status, str(embedding)),
                )
            else:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, sprint_id, estimate, status) "
                    "VALUES (%s, 'story', 'ticket', %s, %s, %s)",
                    (tid, sprint_id, estimate, status),
                )
        conn.commit()
    finally:
        conn.close()
    return tid


def _make_dependency(ticket_id: str, depends_on_id: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ticket_dependencies (ticket_id, depends_on_id) VALUES (%s, %s)",
                (ticket_id, depends_on_id),
            )
        conn.commit()
    finally:
        conn.close()


# ── suggest_tickets ──────────────────────────────────────────────────────────

async def test_suggest_tickets_sprint_not_found():
    async with AsyncSessionLocal() as db:
        result = await sprint_planner.suggest_tickets(db, sprint_id=999999999)
    assert result is None


async def test_suggest_tickets_no_goal_embedding_returns_empty():
    sid = _make_sprint(goal_embedding=None)
    async with AsyncSessionLocal() as db:
        result = await sprint_planner.suggest_tickets(db, sprint_id=sid)
    assert result == []


async def test_suggest_tickets_ranked_and_limited():
    sid = _make_sprint(goal_embedding=_E1)
    _make_ticket(embedding=_E1, estimate="M")  # similarity 1.0
    _make_ticket(embedding=_E2, estimate="S")  # similarity ~0.994
    _make_ticket(embedding=_E3, estimate="L")  # similarity 0.0
    # already in a sprint -> excluded regardless of similarity
    _make_ticket(embedding=_E1, sprint_id=sid, estimate="S")

    async with AsyncSessionLocal() as db:
        result = await sprint_planner.suggest_tickets(db, sprint_id=sid, top_n=2)

    assert len(result) == 2
    scores = [r["similarity_score"] for r in result]
    assert scores == sorted(scores, reverse=True)
    assert result[0]["similarity_score"] == 1.0
    assert result[0]["estimated_points"] == 3  # M


# ── find_related_tickets ─────────────────────────────────────────────────────

async def test_find_related_tickets_ticket_not_found():
    async with AsyncSessionLocal() as db:
        result = await sprint_planner.find_related_tickets(db, ticket_id=f"{_PREFIX}-missing")
    assert result is None


async def test_find_related_tickets_no_embedding_returns_empty():
    tid = _make_ticket(embedding=None)
    async with AsyncSessionLocal() as db:
        result = await sprint_planner.find_related_tickets(db, ticket_id=tid)
    assert result == []


async def test_find_related_tickets_threshold_filters_and_sorts():
    tid = _make_ticket(embedding=_E1)
    close = _make_ticket(embedding=_E2)
    far = _make_ticket(embedding=_E3)

    async with AsyncSessionLocal() as db:
        result = await sprint_planner.find_related_tickets(db, ticket_id=tid, threshold=0.8, top_n=10)

    ids = [r["ticket_id"] for r in result]
    assert close in ids
    assert far not in ids
    assert tid not in ids


# ── plan_sprint ───────────────────────────────────────────────────────────────

async def test_plan_sprint_topo_orders_and_respects_capacity():
    done = _make_ticket(status="done")
    eligible_no_dep = _make_ticket(estimate="S")       # 2 pts, no deps
    eligible_on_done = _make_ticket(estimate="S")      # 2 pts, depends on done
    blocked = _make_ticket(estimate="M")               # depends on a not-done ticket
    _make_dependency(eligible_on_done, done)
    _make_dependency(blocked, eligible_no_dep)

    async with AsyncSessionLocal() as db:
        result = await sprint_planner.plan_sprint(db, board_id=1, capacity_points=3)

    proposed_ids = [p["ticket_id"] for p in result["proposed_tickets"]]
    unscheduled_ids = [u["ticket_id"] for u in result["unscheduled"]]

    assert blocked not in proposed_ids and blocked not in unscheduled_ids  # never eligible at all
    assert eligible_no_dep in proposed_ids
    assert eligible_on_done in proposed_ids or eligible_on_done in unscheduled_ids
    assert result["total_points"] <= 3
    assert result["capacity_points"] == 3


async def test_plan_sprint_overflow_goes_to_unscheduled():
    t1 = _make_ticket(estimate="L")  # 5 pts
    t2 = _make_ticket(estimate="L")  # 5 pts

    async with AsyncSessionLocal() as db:
        result = await sprint_planner.plan_sprint(db, board_id=1, capacity_points=5)

    proposed_ids = [p["ticket_id"] for p in result["proposed_tickets"]]
    unscheduled_ids = [u["ticket_id"] for u in result["unscheduled"]]
    assert len(proposed_ids) == 1
    assert len(unscheduled_ids) == 1
    assert set(proposed_ids + unscheduled_ids) == {t1, t2}
