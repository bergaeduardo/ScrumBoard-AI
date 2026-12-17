"""Direct (non-HTTP) calls into app.usecases.auto_assign.auto_assign — exercises
branches that the HTTP-routed test_auto_assign.py already covers behaviorally,
calling the real usecase function against a real DB session."""
import uuid

import psycopg2
import pytest
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import auto_assign as auto_assign_svc

# auto_assign() selects ALL rows from `agents` with no filter; the conftest
# autouse admin fixture would otherwise contaminate every score/threshold
# comparison in this file (ties always go to whichever agent was inserted
# first). no_db skips seeding that admin row.
pytestmark = pytest.mark.no_db

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "aad-tst"
_DIM = 1536
_VEC_A = [1.0] + [0.0] * (_DIM - 1)
_VEC_B = [0.0, 1.0] + [0.0] * (_DIM - 2)


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


def _make_agent(capabilities=None) -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agents (name, role_scrum, token_hash, is_admin, capabilities) "
                "VALUES (%s, 'dev', 'x', false, %s::jsonb) RETURNING id",
                (f"{_PREFIX}-{uuid.uuid4().hex[:8]}", _json_list(capabilities or [])),
            )
            agent_id = cur.fetchone()[0]
        conn.commit()
        return agent_id
    finally:
        conn.close()


def _json_list(items: list[str]) -> str:
    import json
    return json.dumps(items)


def _make_ticket(embedding=None, assignee_id=None, required_skills=None) -> str:
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            if embedding is not None:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, assignee_id, required_skills, embedding) "
                    "VALUES (%s, 'feat', 'ticket', %s, %s::jsonb, %s::vector)",
                    (tid, assignee_id, _json_list(required_skills or []), str(embedding)),
                )
            else:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, assignee_id, required_skills) "
                    "VALUES (%s, 'feat', 'ticket', %s, %s::jsonb)",
                    (tid, assignee_id, _json_list(required_skills or [])),
                )
        conn.commit()
    finally:
        conn.close()
    return tid


def _record_action(agent_id: int, action: str, ticket_id: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id) VALUES (%s, %s, %s)",
                (agent_id, action, ticket_id),
            )
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


async def test_auto_assign_ticket_not_found_raises_value_error():
    async with AsyncSessionLocal() as db:
        try:
            await auto_assign_svc.auto_assign(db, f"{_PREFIX}-nonexistent")
            assert False, "expected ValueError"
        except ValueError as exc:
            assert "not found" in str(exc)


async def test_auto_assign_already_assigned_returns_conflict():
    agent_id = _make_agent()
    tid = _make_ticket(assignee_id=agent_id)
    async with AsyncSessionLocal() as db:
        result = await auto_assign_svc.auto_assign(db, tid)
    assert result == {"conflict": True, "assignee_id": agent_id}


async def test_auto_assign_no_agents_returns_no_agents():
    tid = _make_ticket()
    async with AsyncSessionLocal() as db:
        result = await auto_assign_svc.auto_assign(db, tid)
    assert result == {"no_agents": True}


async def test_auto_assign_no_embedding_defaults_to_neutral_similarity():
    """ticket.embedding is None -> similarity hard-codes to 0.5, bypassing the
    ticket_vec-is-not-None threshold check entirely."""
    agent_id = _make_agent()
    tid = _make_ticket(embedding=None)
    async with AsyncSessionLocal() as db:
        result = await auto_assign_svc.auto_assign(db, tid)
    assert result["agent_id"] == agent_id
    # score = 0.6*0.5 (neutral similarity) + 0.4*0.5 (no actions -> neutral success)
    assert abs(result["score"] - 0.5) < 1e-6


async def test_auto_assign_low_similarity_below_threshold_returns_no_match():
    """ticket has an embedding, agent's only completed ticket is orthogonal
    (similarity ~0.0) -> below the 0.5 threshold -> no_match."""
    agent_id = _make_agent()
    past_id = _make_ticket(embedding=_VEC_B)
    _record_action(agent_id, "complete", past_id)
    tid = _make_ticket(embedding=_VEC_A)

    async with AsyncSessionLocal() as db:
        result = await auto_assign_svc.auto_assign(db, tid)
    assert result == {"no_match": True}


async def test_auto_assign_capability_boost_from_matching_skills():
    agent_id = _make_agent(capabilities=["python", "sql"])
    past_id = _make_ticket(embedding=_VEC_A)
    _record_action(agent_id, "complete", past_id)
    tid = _make_ticket(embedding=_VEC_A, required_skills=["python"])

    async with AsyncSessionLocal() as db:
        result = await auto_assign_svc.auto_assign(db, tid)

    assert result["agent_id"] == agent_id
    # similarity=1.0 (identical vecs), success_rate=1.0 (1 complete, 0 reject),
    # capability_boost = 1 match * 0.1 => score = 0.6*1 + 0.4*1 + 0.1 = 1.1
    assert abs(result["score"] - 1.1) < 1e-6
