import hashlib

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = (
    DATABASE_URL
    .replace("postgresql+asyncpg://", "postgresql://")
)


def _cleanup_sync(name: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name = %s", (name,))
            cur.execute("DELETE FROM users WHERE email = %s", (f"agent.{name}@scrumboard.local",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_create_agent_returns_token(client, admin_headers):
    resp = await client.post("/agents", json={"name": "test-agent", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert "token" in data
    assert len(data["token"]) == 64
    assert "token_hash" not in data
    _cleanup_sync("test-agent")


async def test_bearer_auth_required(client, admin_headers):
    resp = await client.post("/agents", json={"name": "auth-test-agent", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
    assert resp.status_code == 201
    token = resp.json()["token"]

    resp_with = await client.get("/boards", headers={"Authorization": f"Bearer {token}"})
    assert resp_with.status_code == 200

    resp_without = await client.get("/boards")
    assert resp_without.status_code == 401

    _cleanup_sync("auth-test-agent")


async def test_token_hash_stored_correctly(client, admin_headers):
    resp = await client.post("/agents", json={"name": "hash-test-agent", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
    assert resp.status_code == 201
    raw_token = resp.json()["token"]
    expected_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT token_hash FROM agents WHERE name = 'hash-test-agent'")
            row = cur.fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == expected_hash
    _cleanup_sync("hash-test-agent")


async def test_orm_models_cover_all_tables():
    from app.domain.models import (
        AcceptanceCriterion,
        Agent,
        Board,
        Comment,
        Event,
        Sprint,
        Ticket,
        TicketDependency,
        User,
    )

    expected = {"users", "agents", "boards", "sprints", "tickets", "acceptance_criteria", "ticket_dependencies", "comments", "events"}
    actual = {cls.__tablename__ for cls in [User, Agent, Board, Sprint, Ticket, AcceptanceCriterion, TicketDependency, Comment, Event]}
    assert actual == expected
