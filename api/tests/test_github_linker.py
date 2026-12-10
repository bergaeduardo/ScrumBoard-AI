import hashlib
import hmac
import json
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.http.routes import github as github_route
from app.main import app
from app.usecases import github_linker

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_TEST_SECRET = "linker-test-secret-xyz"
_SYSTEM_ACTOR = 0


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _post_event(client, event_type: str, payload: dict, secret: str = _TEST_SECRET):
    body = json.dumps(payload).encode()
    return client.post(
        "/github/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": _sign(secret, body),
            "X-GitHub-Event": event_type,
            "X-GitHub-Delivery": f"lnk-tst-{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )


def _db_cleanup(prefix: str, ticket_id: str | None = None) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM github_events WHERE delivery_id LIKE 'lnk-tst-%'")
            if ticket_id:
                cur.execute("DELETE FROM audit_entries WHERE resource_id = %s", (ticket_id,))
                cur.execute("DELETE FROM agent_actions WHERE ticket_id = %s", (ticket_id,))
                cur.execute("DELETE FROM events WHERE ticket_id = %s", (ticket_id,))
                cur.execute("DELETE FROM tickets WHERE id = %s", (ticket_id,))
            cur.execute("DELETE FROM agents WHERE name LIKE 'lnk-tst-%'")
            cur.execute("DELETE FROM users WHERE email LIKE 'agent.lnk-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(monkeypatch, admin_headers):
    monkeypatch.setattr(github_route, "_SECRET", _TEST_SECRET)
    monkeypatch.setattr(github_linker, "GITHUB_ACTOR_ID", _SYSTEM_ACTOR)

    prefix = f"lnk-tst-{uuid.uuid4().hex[:6]}"
    ticket_id = f"SCRUM-{uuid.uuid4().int % 90000 + 10000}"
    _db_cleanup(prefix, ticket_id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/agents", json={"name": f"lnk-tst-dev-{prefix[-6:]}", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        dev = resp.json()
        dev_headers = {"Authorization": f"Bearer {dev['token']}"}

        resp = await client.post("/tickets", json={"id": ticket_id, "type": "story", "title": "Linker test"}, headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"})
        assert resp.status_code == 201
        resp = await client.post(f"/tickets/{ticket_id}/claim", json={"actor_id": dev["id"]}, headers={**dev_headers, "Idempotency-Key": f"idem-claim-{ticket_id}"})
        assert resp.status_code == 200

    yield {"prefix": prefix, "ticket_id": ticket_id, "dev_id": dev["id"], "dev_headers": dev_headers}
    _db_cleanup(prefix, ticket_id)


# SCRUM-034 AC1: PR opened with ticket ref → submit_review called
async def test_pr_opened_triggers_submit_review(setup):
    pr_sha = "deadbeef1234"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {
                "title": "My feature",
                "body": f"fixes {setup['ticket_id']}",
                "merged": False,
                "head": {"sha": pr_sha},
            },
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status, commit_sha FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == "in_review"
    assert row[1] == pr_sha


# SCRUM-034 AC2: PR body with no ticket ref → no-op
async def test_pr_no_reference_is_noop(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {
                "title": "Unrelated PR",
                "body": "No ticket reference here",
                "merged": False,
                "head": {"sha": "aabbccdd"},
            },
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    # Ticket status unchanged (still in_progress from fixture)
    assert row[0] == "in_progress"


# SCRUM-034 AC3: PR referencing unknown ticket → no crash
async def test_pr_unknown_ticket_no_crash(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {
                "title": "PR",
                "body": "fixes SCRUM-99999",
                "merged": False,
                "head": {"sha": "aabbccdd"},
            },
        })
    assert resp.status_code == 200


# SCRUM-034 AC4: PR opened sets commit_sha to head SHA
async def test_pr_sets_commit_sha(setup):
    expected_sha = "cafebabe5678"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {
                "title": f"fixes {setup['ticket_id']}",
                "body": "",
                "merged": False,
                "head": {"sha": expected_sha},
            },
        })

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT commit_sha FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == expected_sha


# SCRUM-035 AC1: PR closed + merged → complete()
async def test_pr_merged_completes_ticket(setup):
    pr_sha = "merge1234"
    # First put ticket in_review via PR opened
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": False, "head": {"sha": pr_sha}},
        })
        resp = await _post_event(client, "pull_request", {
            "action": "closed",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": True, "head": {"sha": pr_sha}},
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == "done"


# SCRUM-035 AC2: PR closed without merge → no-op
async def test_pr_closed_not_merged_noop(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "pull_request", {
            "action": "closed",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": False, "head": {"sha": "aa"}},
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == "in_progress"


# SCRUM-035 AC3: PR merged for ticket in wrong status → no crash
async def test_pr_merged_wrong_status_no_crash(setup):
    # Ticket is in_progress, not in_review — complete() will raise DomainError
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "pull_request", {
            "action": "closed",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": True, "head": {"sha": "aa"}},
        })
    assert resp.status_code == 200  # linker swallows the error


# SCRUM-035 AC4: complete uses GITHUB_ACTOR_ID (system actor), not ticket assignee
async def test_pr_merged_uses_system_actor(setup, monkeypatch):
    # Use a sentinel actor_id distinct from the dev agent to prove the linker uses GITHUB_ACTOR_ID
    sentinel_actor_id = 99999
    monkeypatch.setattr(github_linker, "GITHUB_ACTOR_ID", sentinel_actor_id)
    pr_sha = "actor-test-sha"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _post_event(client, "pull_request", {
            "action": "opened",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": False, "head": {"sha": pr_sha}},
        })
        resp = await _post_event(client, "pull_request", {
            "action": "closed",
            "pull_request": {"title": f"fixes {setup['ticket_id']}", "body": "", "merged": True, "head": {"sha": pr_sha}},
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT actor_id FROM events WHERE ticket_id = %s AND type = 'ticket.completed'",
                (setup["ticket_id"],),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row[0] == sentinel_actor_id


# SCRUM-036 AC1: push with commit message mentioning ticket → commit_sha updated
async def test_push_updates_commit_sha(setup):
    new_sha = "push-sha-abc"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "push", {
            "ref": "refs/heads/main",
            "commits": [{"id": new_sha, "message": f"feat: implement {setup['ticket_id']}"}],
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT commit_sha FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == new_sha


# SCRUM-036 AC2: multiple commits → commit_sha is last commit's SHA
async def test_push_multiple_commits_last_wins(setup):
    last_sha = "last-commit-sha"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "push", {
            "ref": "refs/heads/main",
            "commits": [
                {"id": "first-sha-aaa", "message": f"fix: start {setup['ticket_id']}"},
                {"id": last_sha, "message": f"fix: finish {setup['ticket_id']}"},
            ],
        })
    assert resp.status_code == 200

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT commit_sha FROM tickets WHERE id = %s", (setup["ticket_id"],))
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == last_sha


# SCRUM-036 AC3: push with no matching ticket ref → no-op
async def test_push_no_reference_noop(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "push", {
            "ref": "refs/heads/main",
            "commits": [{"id": "new-sha", "message": "chore: update dependencies"}],
        })
    assert resp.status_code == 200


# SCRUM-036 AC4: push referencing non-existent ticket → silently skipped
async def test_push_unknown_ticket_skipped(setup):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await _post_event(client, "push", {
            "ref": "refs/heads/main",
            "commits": [{"id": "some-sha", "message": "fix: SCRUM-99998 nonexistent"}],
        })
    assert resp.status_code == 200
