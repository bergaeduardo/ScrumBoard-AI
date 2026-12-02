"""
Test configuration for SCRUM-070 auth tests.

test_create_agent_requires_auth needs at least one agent in the DB so that
bootstrap mode is NOT active and the endpoint enforces auth (401).

test_non_admin_forbidden needs an EMPTY agents table so that bootstrap mode
IS active and the unauthenticated setup call returns 201.
"""
import hashlib
import secrets

import psycopg2
import pytest

from app.adapters.db import DATABASE_URL

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_CONFTEST_AGENT_NAME = "_conftest-admin-scrum070"


def _create_admin_agent_sync() -> None:
    raw_token = secrets.token_hex(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO agents (name, role_scrum, token_hash, is_admin) "
                "VALUES (%s, %s, %s, TRUE)",
                (_CONFTEST_AGENT_NAME, "admin", token_hash),
            )
        conn.commit()
    finally:
        conn.close()


def _remove_conftest_agent_sync() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name = %s", (_CONFTEST_AGENT_NAME,))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture(autouse=True)
def manage_agent_db_state(request):
    """Pre-seed an admin agent for tests that require auth enforcement.

    test_create_agent_requires_auth: an admin must exist so bootstrap mode
    is inactive and the unauthenticated POST returns 401.

    All other tests run with no conftest-seeded agent so the table is clean.
    """
    if request.node.get_closest_marker("no_db"):
        yield
        return
    if request.node.name == "test_create_agent_requires_auth":
        _create_admin_agent_sync()
    yield
    _remove_conftest_agent_sync()
