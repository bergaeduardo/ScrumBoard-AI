"""Direct (non-HTTP) calls into app.usecases.import_export.ImportExportService."""
import uuid

import psycopg2
import pytest_asyncio
import yaml

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases.import_export import ImportExportService

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "impd-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id LIKE %s", (f"{_PREFIX}-%",))
            cur.execute("DELETE FROM tickets WHERE id LIKE %s", (f"{_PREFIX}-%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


async def test_import_ticket_creates_ticket_and_criteria_and_event():
    svc = ImportExportService()
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    yaml_str = yaml.dump({
        "id": tid,
        "type": "story",
        "title": "Imported ticket",
        "body": "desc",
        "estimate": "M",
        "files_touched": ["a.py"],
        "unexpected_field": "should be dropped",
        "acceptance_criteria": [
            {"description": "works", "runner": "pytest", "target": "tests/test_x.py"},
        ],
    })

    async with AsyncSessionLocal() as db:
        ticket = await svc.import_ticket(db, yaml_str, actor_id=7)

    assert ticket.id == tid
    assert ticket.title == "Imported ticket"

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM acceptance_criteria WHERE ticket_id = %s", (tid,))
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT actor_id, type FROM events WHERE ticket_id = %s AND type = 'ticket.imported'", (tid,))
            row = cur.fetchone()
            assert row == (7, "ticket.imported")
    finally:
        conn.close()


async def test_import_ticket_without_criteria():
    svc = ImportExportService()
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    yaml_str = yaml.dump({"id": tid, "type": "bug", "title": "No criteria"})

    async with AsyncSessionLocal() as db:
        ticket = await svc.import_ticket(db, yaml_str, actor_id=1)

    assert ticket.type == "bug"


async def test_export_ticket_not_found():
    svc = ImportExportService()
    async with AsyncSessionLocal() as db:
        result = await svc.export_ticket(db, f"{_PREFIX}-missing")
    assert result is None


async def test_export_ticket_includes_criteria_when_present():
    svc = ImportExportService()
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tickets (id, type, title, body, estimate, files_touched) "
                "VALUES (%s, 'story', 'Exported', 'desc', 'S', '[\"x.py\"]'::jsonb)",
                (tid,),
            )
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) VALUES (%s, 'd', 'pytest', 't')",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        data = await svc.export_ticket(db, tid)

    assert data["id"] == tid
    assert data["assignee_id"] is None
    assert "acceptance_criteria" in data
    assert len(data["acceptance_criteria"]) == 1


async def test_export_ticket_without_criteria_omits_key():
    svc = ImportExportService()
    tid = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO tickets (id, type, title) VALUES (%s, 'story', 'No criteria')", (tid,))
        conn.commit()
    finally:
        conn.close()

    async with AsyncSessionLocal() as db:
        data = await svc.export_ticket(db, tid)

    assert "acceptance_criteria" not in data
    assert data["files_touched"] == []
