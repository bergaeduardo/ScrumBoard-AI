import csv
import io
from unittest.mock import AsyncMock, MagicMock

from httpx import ASGITransport, AsyncClient

import pytest

from app.main import app
from app.adapters.db import get_db
from app.http.middleware.auth import require_auth


class _FakeAgent:
    id = 0
    name = "test"
    token_hash = ""
    capabilities = []
    is_admin = False


@pytest.fixture(autouse=True)
def _override_require_auth():
    app.dependency_overrides[require_auth] = lambda: _FakeAgent()
    yield
    app.dependency_overrides.pop(require_auth, None)


def _make_ticket(
    id, title, type_="story", status="todo", estimate=3, assignee_id=None, rework_count=0
):
    t = MagicMock()
    t.id = id
    t.title = title
    t.type = type_
    t.status = status
    t.estimate = estimate
    t.assignee_id = assignee_id
    t.rework_count = rework_count
    return t


def _make_sprint(id, board_id=1, status="active"):
    s = MagicMock()
    s.id = id
    s.board_id = board_id
    s.status = status
    return s


async def test_csv_export_returns_correct_headers():
    sprint = _make_sprint(id=10)
    tickets = [_make_ticket(1, "Fix bug"), _make_ticket(2, "Add feature")]

    sprint_result = MagicMock()
    sprint_result.scalar_one_or_none.return_value = sprint

    tickets_result = MagicMock()
    tickets_result.scalars.return_value.all.return_value = tickets

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=[sprint_result, tickets_result])

    async def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/boards/1/export.csv")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]

    reader = csv.reader(io.StringIO(resp.text))
    header = next(reader)
    assert header == ["id", "title", "type", "status", "estimate", "assignee_id", "rework_count"]


async def test_csv_export_row_count_matches_tickets():
    sprint = _make_sprint(id=10)
    tickets = [
        _make_ticket(1, "T1"),
        _make_ticket(2, "T2"),
        _make_ticket(3, "T3"),
    ]

    sprint_result = MagicMock()
    sprint_result.scalar_one_or_none.return_value = sprint

    tickets_result = MagicMock()
    tickets_result.scalars.return_value.all.return_value = tickets

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=[sprint_result, tickets_result])

    async def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/boards/1/export.csv")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200
    reader = csv.reader(io.StringIO(resp.text))
    rows = list(reader)
    assert len(rows) == 4  # 1 header + 3 tickets


async def test_csv_export_returns_404_when_no_active_sprint():
    sprint_result = MagicMock()
    sprint_result.scalar_one_or_none.return_value = None

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=sprint_result)

    async def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.get("/boards/99/export.csv")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 404
    assert resp.json()["detail"] == "No active sprint for this board"
