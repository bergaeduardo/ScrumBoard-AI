"""Direct (non-HTTP) calls into app.usecases.github_linker."""
import uuid
from unittest.mock import AsyncMock, patch

import psycopg2
import pytest_asyncio

from app.adapters.db import AsyncSessionLocal, DATABASE_URL
from app.usecases import github_linker

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "ghld-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tickets WHERE id LIKE 'SCRUM-%' AND title = 'linker'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    _cleanup()
    yield
    _cleanup()


def _new_ticket_id() -> str:
    """_extract_ticket_ids only matches the SCRUM-<digits> pattern."""
    return f"SCRUM-{uuid.uuid4().int % 90000 + 10000}"


def _make_ticket(tid: str, status: str = "in_progress", assignee_id=None) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tickets (id, type, title, status, assignee_id) VALUES (%s, 'story', 'linker', %s, %s)",
                (tid, status, assignee_id),
            )
        conn.commit()
    finally:
        conn.close()


def test_extract_ticket_ids_is_case_insensitive_and_dedupes_format():
    ids = github_linker._extract_ticket_ids("fixes scrum-12 and SCRUM-34, see Scrum-12 again")
    assert ids == ["SCRUM-12", "SCRUM-34", "SCRUM-12"]


def test_extract_ticket_ids_empty_text():
    assert github_linker._extract_ticket_ids("") == []
    assert github_linker._extract_ticket_ids(None) == []


# ── handle_pull_request ──────────────────────────────────────────────────────

async def test_handle_pull_request_no_ticket_ref_is_noop():
    async with AsyncSessionLocal() as db:
        await github_linker.handle_pull_request(db, {"action": "opened", "pull_request": {"title": "x", "body": "nothing here"}})
    # no exception means no-op worked


async def test_handle_pull_request_unknown_ticket_skipped():
    async with AsyncSessionLocal() as db:
        await github_linker.handle_pull_request(
            db, {"action": "opened", "pull_request": {"title": f"fixes {_new_ticket_id()}", "body": "", "head": {"sha": "x"}}},
        )


async def test_handle_pull_request_opened_calls_submit_review():
    tid = _new_ticket_id()
    _make_ticket(tid, status="in_progress")

    with patch("app.usecases.github_linker.ticket_svc") as mock_svc:
        mock_svc.submit_review = AsyncMock()
        async with AsyncSessionLocal() as db:
            await github_linker.handle_pull_request(
                db,
                {"action": "opened", "pull_request": {"title": f"fixes {tid}", "body": "", "head": {"sha": "abc123"}}},
            )

    mock_svc.submit_review.assert_awaited_once()
    args = mock_svc.submit_review.call_args.args
    assert args[1] == tid
    assert args[2] == "abc123"


async def test_handle_pull_request_submit_review_domain_error_is_swallowed():
    from app.domain.state_machine import DomainError

    tid = _new_ticket_id()
    _make_ticket(tid, status="todo")  # not in_progress -> submit_review's own transition would fail

    with patch("app.usecases.github_linker.ticket_svc") as mock_svc:
        mock_svc.submit_review = AsyncMock(side_effect=DomainError("bad state"))
        async with AsyncSessionLocal() as db:
            await github_linker.handle_pull_request(
                db,
                {"action": "opened", "pull_request": {"title": f"fixes {tid}", "body": "", "head": {"sha": "abc"}}},
            )
    # no exception propagated -> swallowed correctly


async def test_handle_pull_request_merged_calls_complete():
    tid = _new_ticket_id()
    _make_ticket(tid, status="in_review")

    with patch("app.usecases.github_linker.ticket_svc") as mock_svc:
        mock_svc.complete = AsyncMock()
        async with AsyncSessionLocal() as db:
            await github_linker.handle_pull_request(
                db,
                {"action": "closed", "pull_request": {"title": f"fixes {tid}", "body": "", "merged": True, "head": {"sha": "x"}}},
            )

    mock_svc.complete.assert_awaited_once()


async def test_handle_pull_request_complete_domain_error_is_swallowed():
    from app.domain.state_machine import DomainError

    tid = _new_ticket_id()
    _make_ticket(tid, status="todo")

    with patch("app.usecases.github_linker.ticket_svc") as mock_svc:
        mock_svc.complete = AsyncMock(side_effect=DomainError("bad state"))
        async with AsyncSessionLocal() as db:
            await github_linker.handle_pull_request(
                db,
                {"action": "closed", "pull_request": {"title": f"fixes {tid}", "body": "", "merged": True, "head": {"sha": "x"}}},
            )


async def test_handle_pull_request_closed_not_merged_is_noop():
    tid = _new_ticket_id()
    _make_ticket(tid, status="in_review")

    with patch("app.usecases.github_linker.ticket_svc") as mock_svc:
        async with AsyncSessionLocal() as db:
            await github_linker.handle_pull_request(
                db,
                {"action": "closed", "pull_request": {"title": f"fixes {tid}", "body": "", "merged": False, "head": {"sha": "x"}}},
            )
    mock_svc.submit_review.assert_not_called()
    mock_svc.complete.assert_not_called()


# ── handle_push ───────────────────────────────────────────────────────────────

async def test_handle_push_no_commits_is_noop():
    async with AsyncSessionLocal() as db:
        await github_linker.handle_push(db, {"commits": []})


async def test_handle_push_updates_commit_sha_last_commit_wins():
    tid = _new_ticket_id()
    _make_ticket(tid, status="in_progress")

    async with AsyncSessionLocal() as db:
        await github_linker.handle_push(db, {
            "commits": [
                {"id": "first-sha", "message": f"start {tid}"},
                {"id": "last-sha", "message": f"finish {tid}"},
            ],
        })

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT commit_sha FROM tickets WHERE id = %s", (tid,))
            assert cur.fetchone()[0] == "last-sha"
    finally:
        conn.close()


async def test_handle_push_unknown_ticket_skipped_without_crash():
    async with AsyncSessionLocal() as db:
        await github_linker.handle_push(db, {
            "commits": [{"id": "sha1", "message": f"fix {_new_ticket_id()}"}],
        })
