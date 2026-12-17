"""Direct (non-HTTP) calls into app.usecases.ticket_search."""
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import ticket_search

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "tsd-tst"
_DIM = 1536
_E1 = [1.0] + [0.0] * (_DIM - 1)
_E2 = [0.0, 1.0] + [0.0] * (_DIM - 2)


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


def _make_ticket(embedding=None, title="ticket", body=None) -> str:
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            if embedding is not None:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, body, embedding) VALUES (%s, 'story', %s, %s, %s::vector)",
                    (tid, title, body, str(embedding)),
                )
            else:
                cur.execute(
                    "INSERT INTO tickets (id, type, title, body) VALUES (%s, 'story', %s, %s)",
                    (tid, title, body),
                )
        conn.commit()
    finally:
        conn.close()
    return tid


# ── search_tickets ───────────────────────────────────────────────────────────

async def test_search_tickets_embedding_success_scores_and_sorts():
    _make_ticket(embedding=_E1, title="alpha")
    _make_ticket(embedding=_E2, title="beta")

    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=_E1)):
        async with AsyncSessionLocal() as db:
            results = await ticket_search.search_tickets(db, "find alpha", top_n=5)

    assert len(results) == 2
    scores = [r["similarity_score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert results[0]["similarity_score"] == 1.0


async def test_search_tickets_embedding_failure_falls_back_to_sql():
    tid = _make_ticket(title="unique-sql-fallback-term")

    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(side_effect=RuntimeError("down"))):
        async with AsyncSessionLocal() as db:
            results = await ticket_search.search_tickets(db, "unique-sql-fallback-term", top_n=5)

    ids = [r["ticket_id"] for r in results]
    assert tid in ids
    assert results[0]["similarity_score"] == 1.0


async def test_search_tickets_no_embedded_tickets_falls_back_to_sql():
    tid = _make_ticket(title="plain-text-only-ticket")

    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=_E1)):
        async with AsyncSessionLocal() as db:
            results = await ticket_search.search_tickets(db, "plain-text-only-ticket", top_n=5)

    ids = [r["ticket_id"] for r in results]
    assert tid in ids


# ── find_similar_tickets ─────────────────────────────────────────────────────

async def test_find_similar_tickets_source_not_found():
    async with AsyncSessionLocal() as db:
        result = await ticket_search.find_similar_tickets(db, f"{_PREFIX}-missing")
    assert result == []


async def test_find_similar_tickets_generates_embedding_when_missing():
    tid = _make_ticket(embedding=None, title="needs embedding")
    other = _make_ticket(embedding=_E1, title="other")

    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(return_value=_E1)):
        async with AsyncSessionLocal() as db:
            result = await ticket_search.find_similar_tickets(db, tid, top_n=5)

    ids = [r["id"] for r in result]
    assert other in ids

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT embedding IS NOT NULL FROM tickets WHERE id = %s", (tid,))
            assert cur.fetchone()[0] is True
    finally:
        conn.close()


async def test_find_similar_tickets_embedding_generation_failure_returns_empty():
    tid = _make_ticket(embedding=None, title="will fail")

    with patch("app.adapters.embeddings.get_embedding", new=AsyncMock(side_effect=RuntimeError("down"))):
        async with AsyncSessionLocal() as db:
            result = await ticket_search.find_similar_tickets(db, tid, top_n=5)

    assert result == []


async def test_find_similar_tickets_ranks_by_score():
    tid = _make_ticket(embedding=_E1, title="source")
    close = _make_ticket(embedding=_E1, title="close")
    far = _make_ticket(embedding=_E2, title="far")

    async with AsyncSessionLocal() as db:
        result = await ticket_search.find_similar_tickets(db, tid, top_n=5)

    ids = [r["id"] for r in result]
    assert ids[0] == close
    assert far in ids
    assert tid not in ids
