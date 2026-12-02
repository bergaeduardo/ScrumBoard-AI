"""
SCRUM-070 — Failing tests that document the auth vulnerability on POST /agents.

All three tests MUST FAIL against the current codebase:
  - test_create_agent_requires_auth: endpoint has no require_auth dependency
  - test_non_admin_forbidden:        no RBAC check; any agent can create agents
  - test_bootstrap_admin_cli:        api/scripts/create_admin.py does not exist yet
"""
import pathlib
from unittest.mock import MagicMock, patch

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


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


async def test_create_agent_requires_auth(client):
    """POST /agents without Authorization must return 401.

    Currently returns 201 — SCRUM-070 vulnerability confirmed.
    Fix: add Depends(require_auth) to create_agent.
    """
    resp = await client.post(
        "/agents",
        json={"name": "unauth-agent-scrum070", "role_scrum": "dev", "max_budget_usd": 1.0},
    )
    if resp.status_code == 201:
        _cleanup_sync("unauth-agent-scrum070")

    assert resp.status_code == 401, (
        f"Expected 401 Unauthorized but got {resp.status_code}. "
        "POST /agents has no require_auth dependency — SCRUM-070 vulnerability confirmed."
    )


async def test_non_admin_forbidden():
    """POST /agents with a non-admin token (role @dev) must return 403.

    Uses app.dependency_overrides to inject a non-admin agent into require_auth,
    so require_admin_auth executes its RBAC check without hitting the database.
    """
    from unittest.mock import MagicMock

    from app.domain.models import Agent
    from app.http.middleware.auth import require_auth

    non_admin_agent = MagicMock(spec=Agent)
    non_admin_agent.is_admin = False
    non_admin_agent.id = "non-admin-id"
    non_admin_agent.name = "non-admin"

    async def _non_admin_auth():
        return non_admin_agent

    app.dependency_overrides[require_auth] = _non_admin_auth
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/agents",
                json={"name": "another-agent", "role_scrum": "dev", "max_budget_usd": 10.0},
                headers={"Authorization": "Bearer fake-token"},
            )
    finally:
        app.dependency_overrides.pop(require_auth, None)

    assert resp.status_code == 403, (
        f"Expected 403 Forbidden but got {resp.status_code}. "
        "require_admin_auth must reject non-admin agents — SCRUM-070 RBAC check."
    )


def test_bootstrap_admin_cli():
    """api/scripts/create_admin.py must exist so ops can bootstrap the first admin agent.

    Currently missing — SCRUM-070 prerequisite not yet implemented.
    """
    script = pathlib.Path(__file__).parent.parent / "scripts" / "create_admin.py"
    assert script.exists(), (
        f"Bootstrap CLI not found at {script}. "
        "api/scripts/create_admin.py must be created as part of the SCRUM-070 fix."
    )


# ---------------------------------------------------------------------------
# SCRUM-070 Sprint 15.1 — attack tests (must fail until the fix lands)
# ---------------------------------------------------------------------------


async def test_create_agent_requires_auth_on_empty_db(client):
    """POST /agents without Authorization must return 401 even when the agents table is empty.

    Patches the first db.execute call in create_agent to simulate an empty agents table,
    so the bootstrap check sees no existing agents (the vulnerable path).
    Currently returns 201 — SCRUM-070 bootstrap mode vulnerability confirmed.
    Fix: remove bootstrap mode; always enforce require_admin_auth.
    """
    _original_execute = AsyncSession.execute
    _calls: list = []

    async def _simulated_empty_db(self, stmt, *args, **kwargs):
        _calls.append(None)
        if len(_calls) == 1:
            # Intercept the bootstrap existence check; pretend no agents exist.
            mock_result = MagicMock()
            mock_result.scalar_one_or_none.return_value = None
            return mock_result
        return await _original_execute(self, stmt, *args, **kwargs)

    with patch.object(AsyncSession, "execute", new=_simulated_empty_db):
        resp = await client.post(
            "/agents",
            json={"name": "unauth-empty-db-scrum070", "role_scrum": "dev", "max_budget_usd": 1.0},
        )
    if resp.status_code == 201:
        _cleanup_sync("unauth-empty-db-scrum070")

    assert resp.status_code == 401, (
        f"Expected 401 Unauthorized but got {resp.status_code}. "
        "POST /agents allows anonymous creation when agents table is empty — "
        "SCRUM-070 bootstrap mode vulnerability confirmed."
    )


def test_no_bootstrap_mode_in_route():
    """create_agent in agents.py must not contain inline bootstrap-mode logic.

    Currently contains inline DB check ('existing = ', 'scalar_one_or_none') and
    does not declare Depends(require_admin_auth) in its signature.
    Fix: remove bootstrap mode; use Depends(require_admin_auth) unconditionally.
    """
    agents_route = pathlib.Path(__file__).parent.parent / "app" / "http" / "routes" / "agents.py"
    source = agents_route.read_text(encoding="utf-8")

    start = source.index("async def create_agent")
    next_def = source.find("\n@router", start + 1)
    fn_body = source[start : next_def if next_def != -1 else len(source)]

    assert "bootstrap" not in fn_body.lower(), (
        "create_agent still references bootstrap mode — "
        "inline bootstrap mode must be removed (SCRUM-070)."
    )
    assert "existing = " not in fn_body, (
        "create_agent still contains inline DB check 'existing = ' — "
        "bootstrap mode must be removed (SCRUM-070)."
    )
    assert "scalar_one_or_none" not in fn_body, (
        "create_agent still contains 'scalar_one_or_none' — "
        "inline bootstrap check must be removed (SCRUM-070)."
    )
    assert "require_admin_auth" in fn_body, (
        "create_agent does not use require_admin_auth as a Depends — "
        "SCRUM-070 fix not applied."
    )
