"""
SCRUM-070 — Failing tests that document the auth vulnerability on POST /agents.

All three tests MUST FAIL against the current codebase:
  - test_create_agent_requires_auth: endpoint has no require_auth dependency
  - test_non_admin_forbidden:        no RBAC check; any agent can create agents
  - test_bootstrap_admin_cli:        api/scripts/create_admin.py does not exist yet
"""
import pathlib

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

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


async def test_non_admin_forbidden(client):
    """POST /agents with a non-admin token (role @dev) must return 403.

    Currently returns 201 — no RBAC enforcement exists.
    Fix: add admin-role guard inside create_agent (or via a dedicated dependency).
    """
    # Exploit the current vulnerability to obtain a real dev token
    bootstrap = await client.post(
        "/agents",
        json={"name": "dev-bootstrap-scrum070", "role_scrum": "dev", "max_budget_usd": 1.0},
    )
    assert bootstrap.status_code == 201, (
        "Bootstrap step failed unexpectedly — cannot proceed with RBAC assertion"
    )
    dev_token = bootstrap.json()["token"]

    resp = await client.post(
        "/agents",
        json={"name": "forbidden-child-scrum070", "role_scrum": "dev", "max_budget_usd": 1.0},
        headers={"Authorization": f"Bearer {dev_token}"},
    )
    _cleanup_sync("dev-bootstrap-scrum070")
    if resp.status_code == 201:
        _cleanup_sync("forbidden-child-scrum070")

    assert resp.status_code == 403, (
        f"Expected 403 Forbidden but got {resp.status_code}. "
        "Non-admin agents must not be allowed to create agents — SCRUM-070 RBAC gap confirmed."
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
