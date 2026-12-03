"""
Test configuration for ScrumBoard-AI.

POST /agents requires admin auth (require_admin_auth, no bootstrap mode).
Every test run seeds one admin agent so fixtures can call POST /agents with
valid credentials. The token is exposed via the `admin_headers` fixture.
"""
import hashlib
import secrets

import psycopg2
import pytest

from app.adapters.db import DATABASE_URL

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_CONFTEST_AGENT_NAME = "_conftest-admin-scrum070"

# Populated by manage_agent_db_state before each test; consumed by admin_headers.
_conftest_admin_raw_token: str = ""


def _create_admin_agent_sync() -> str:
    """Upsert the conftest admin agent and return its raw bearer token."""
    global _conftest_admin_raw_token
    raw_token = secrets.token_hex(32)
    _conftest_admin_raw_token = raw_token
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name = %s", (_CONFTEST_AGENT_NAME,))
            cur.execute(
                "INSERT INTO agents (name, role_scrum, token_hash, is_admin) "
                "VALUES (%s, %s, %s, TRUE)",
                (_CONFTEST_AGENT_NAME, "admin", token_hash),
            )
        conn.commit()
    finally:
        conn.close()
    return raw_token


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
    """Seed the conftest admin agent before every test, remove it after.

    This ensures POST /agents (which requires admin auth) is always callable
    via the `admin_headers` fixture regardless of test order.
    """
    if request.node.get_closest_marker("no_db"):
        yield
        return
    _create_admin_agent_sync()
    yield
    _remove_conftest_agent_sync()


@pytest.fixture
def admin_headers():
    """Return Authorization headers for the conftest admin agent."""
    return {"Authorization": f"Bearer {_conftest_admin_raw_token}"}
