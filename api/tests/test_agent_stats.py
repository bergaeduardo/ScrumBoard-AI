import uuid
from datetime import datetime, timedelta, timezone

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL, AsyncSessionLocal
from app.main import app
from app.usecases import agent_stats

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "agst-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM users  WHERE email LIKE %s", (f"agent.{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def agent_id(admin_headers):
    _cleanup()
    name = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        aid = resp.json()["id"]
    yield aid
    _cleanup()


def _insert_action(agent_id: int, action: str, ticket_id: str, occurred_at: datetime) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agent_actions (agent_id, action, ticket_id, occurred_at) VALUES (%s, %s, %s, %s)",
                (agent_id, action, ticket_id, occurred_at),
            )
        conn.commit()
    finally:
        conn.close()


async def test_get_stats_returns_none_for_unknown_agent():
    async with AsyncSessionLocal() as db:
        result = await agent_stats.get_stats(db, agent_id=999999999)
    assert result is None


async def test_record_action_persists_and_counts(agent_id):
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        await agent_stats.record_action(db, agent_id, "claim", tid)
        await db.commit()

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT agent_id, action, ticket_id FROM agent_actions WHERE ticket_id = %s",
                (tid,),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    assert row == (agent_id, "claim", tid)

    async with AsyncSessionLocal() as db:
        stats = await agent_stats.get_stats(db, agent_id)
    assert stats["agent_id"] == agent_id
    assert stats["claimed"] == 1
    assert stats["completed"] == 0
    assert stats["rejected"] == 0
    assert stats["avg_seconds_to_complete"] is None


async def test_get_stats_counts_multiple_action_types(agent_id):
    tid_a = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    tid_b = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    tid_c = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc)
    _insert_action(agent_id, "claim", tid_a, now)
    _insert_action(agent_id, "claim", tid_b, now)
    _insert_action(agent_id, "complete", tid_a, now)
    _insert_action(agent_id, "reject", tid_c, now)

    async with AsyncSessionLocal() as db:
        stats = await agent_stats.get_stats(db, agent_id)

    assert stats["claimed"] == 2
    assert stats["completed"] == 1
    assert stats["rejected"] == 1


async def test_avg_seconds_to_complete_computed_from_claim_and_complete(agent_id):
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    claimed_at = datetime.now(timezone.utc)
    completed_at = claimed_at + timedelta(seconds=120)
    _insert_action(agent_id, "claim", tid, claimed_at)
    _insert_action(agent_id, "complete", tid, completed_at)

    async with AsyncSessionLocal() as db:
        stats = await agent_stats.get_stats(db, agent_id)

    assert stats["avg_seconds_to_complete"] == 120.0


async def test_negative_delta_excluded_from_average(agent_id):
    """A complete timestamped before its claim must not be counted as a real duration."""
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    claimed_at = datetime.now(timezone.utc)
    completed_at = claimed_at - timedelta(seconds=60)
    _insert_action(agent_id, "claim", tid, claimed_at)
    _insert_action(agent_id, "complete", tid, completed_at)

    async with AsyncSessionLocal() as db:
        stats = await agent_stats.get_stats(db, agent_id)

    assert stats["completed"] == 1
    assert stats["avg_seconds_to_complete"] is None
