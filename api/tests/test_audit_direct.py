"""Direct (non-HTTP) calls into app.usecases.audit."""
import uuid

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import audit

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "audd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM audit_entries WHERE resource_id LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


async def test_record_persists_entry():
    rid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        await audit.record(db, actor_id=1, resource_type="ticket", resource_id=rid, action="claimed", payload={"k": "v"})
        await db.commit()

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT actor_id, action, payload FROM audit_entries WHERE resource_id = %s", (rid,))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row == (1, "claimed", {"k": "v"})


async def test_query_entries_paginates_and_shapes_items():
    rid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    async with AsyncSessionLocal() as db:
        await audit.record(db, actor_id=2, resource_type="ticket", resource_id=rid, action="claimed")
        await audit.record(db, actor_id=2, resource_type="ticket", resource_id=rid, action="completed")
        await db.commit()

        result = await audit.query_entries(db, resource_type="ticket", resource_id=rid, offset=0, limit=50)

    assert result["total"] == 2
    assert result["offset"] == 0
    assert result["limit"] == 50
    actions = {item["action"] for item in result["items"]}
    assert actions == {"claimed", "completed"}
    assert all(item["resource_id"] == rid for item in result["items"])


async def test_query_entries_empty_for_unknown_resource():
    async with AsyncSessionLocal() as db:
        result = await audit.query_entries(db, resource_type="ticket", resource_id=f"{_PREFIX}-none")
    assert result["items"] == []
    assert result["total"] == 0
