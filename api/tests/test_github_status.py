import json
import subprocess
import uuid

import psycopg2
import pytest_asyncio
import respx
from httpx import ASGITransport, AsyncClient, Response

from app.adapters import github_api
from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_TEST_TOKEN = "ghs-test-token-xyz"
_TEST_REPO = "test-owner/test-repo"
_TEST_SHA = "abc123def456"


def _db_cleanup(ticket_id: str, agent_name_prefix: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM audit_entries WHERE resource_id = %s", (ticket_id,))
            cur.execute("DELETE FROM agent_actions WHERE ticket_id = %s", (ticket_id,))
            cur.execute("DELETE FROM events WHERE ticket_id = %s", (ticket_id,))
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id = %s", (ticket_id,))
            cur.execute("DELETE FROM tickets WHERE id = %s", (ticket_id,))
            cur.execute("DELETE FROM agents WHERE name LIKE %s", (f"{agent_name_prefix}%",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", (f"agent.{agent_name_prefix}%",))
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def setup(monkeypatch, admin_headers):
    monkeypatch.setattr(github_api, "_GITHUB_TOKEN", _TEST_TOKEN)
    monkeypatch.setattr(github_api, "_GITHUB_REPO", _TEST_REPO)

    prefix = f"gs-tst-{uuid.uuid4().hex[:6]}"
    ticket_id = f"SCRUM-{uuid.uuid4().int % 90000 + 10000}"
    _db_cleanup(ticket_id, prefix)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # dev agent (assignee)
        resp = await client.post("/agents", json={"name": f"{prefix}-dev", "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        dev = resp.json()
        dev_headers = {"Authorization": f"Bearer {dev['token']}"}

        # qa agent (reviewer — must be different from assignee for review_gate; role=reviewer for /verify)
        resp = await client.post("/agents", json={"name": f"{prefix}-qa", "role_scrum": "reviewer", "max_budget_usd": 1.0}, headers=admin_headers)
        assert resp.status_code == 201
        qa = resp.json()
        qa_headers = {"Authorization": f"Bearer {qa['token']}"}

        resp = await client.post("/tickets", json={"id": ticket_id, "type": "story", "title": "Status test"}, headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"})
        assert resp.status_code == 201
        resp = await client.post(f"/tickets/{ticket_id}/claim", json={"actor_id": dev["id"]}, headers={**dev_headers, "Idempotency-Key": f"idem-claim-{ticket_id}"})
        assert resp.status_code == 200

    yield {
        "ticket_id": ticket_id,
        "dev_headers": dev_headers,
        "qa_headers": qa_headers,
        "prefix": prefix,
    }
    _db_cleanup(ticket_id, prefix)


# AC1: submit_review (→ in_review) posts state=pending
@respx.mock
async def test_in_review_posts_pending_status(setup):
    expected_url = f"https://api.github.com/repos/{_TEST_REPO}/statuses/{_TEST_SHA}"
    mock_route = respx.post(expected_url).mock(return_value=Response(201, json={"state": "pending"}))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/submit_review",
            json={"commit_sha": _TEST_SHA},
            headers={**setup["dev_headers"], "Idempotency-Key": f"idem-submit-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    assert mock_route.called
    body = json.loads(mock_route.calls[0].request.content)
    assert body["state"] == "pending"
    assert body["description"] == "In review"
    assert body["context"] == "scrumboard-ai"


def _git_repo(path, filename: str, content: str) -> str:
    """Crear un repo git real y descartable en *path* con un archivo; devuelve su HEAD.

    SCRUM-082: /verify exige `git rev-parse HEAD` == `ticket.commit_sha` y worktree
    limpio, así que un worktree de test ya no puede ser un directorio sin `.git`.
    """
    path.mkdir(parents=True, exist_ok=True)
    def run(*args):
        return subprocess.run(["git", *args], cwd=str(path), capture_output=True, text=True, check=True)
    run("init", "-q")
    run("config", "user.email", "test@example.com")
    run("config", "user.name", "test")
    (path / filename).write_text(content)
    run("add", "-A")
    run("commit", "-q", "-m", "initial")
    return run("rev-parse", "HEAD").stdout.strip()


# AC2: complete (→ done) posts state=success
@respx.mock
async def test_done_posts_success_status(setup, tmp_path, monkeypatch):
    # /verify resuelve el worktree del ticket (SCRUM-075), exige al menos un
    # criterio (SCRUM-091) y, desde SCRUM-082, exige HEAD == commit_sha: el commit
    # real del worktree reemplaza a _TEST_SHA (constante, no es un hash real) en
    # submit_review y en la URL que el mock de GitHub espera.
    worktree = tmp_path / setup["ticket_id"]
    commit_sha = _git_repo(worktree, "test_ok.py", "def test_ok():\n    assert True\n")
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    expected_url = f"https://api.github.com/repos/{_TEST_REPO}/statuses/{commit_sha}"
    mock_route = respx.post(expected_url).mock(return_value=Response(201, json={}))

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, 'criterio de humo', 'pytest', 'test_ok.py')",
                (setup["ticket_id"],),
            )
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # submit_review advances ticket to in_review (call 0 → pending)
        await client.post(
            f"/tickets/{setup['ticket_id']}/submit_review",
            json={"commit_sha": commit_sha},
            headers={**setup["dev_headers"], "Idempotency-Key": f"idem-submit-{setup['ticket_id']}"},
        )
        # verify advances ticket to approved (no GitHub API call)
        r_verify = await client.post(
            f"/tickets/{setup['ticket_id']}/verify",
            headers={**setup["qa_headers"], "Idempotency-Key": f"idem-verify-{setup['ticket_id']}"},
        )
        assert r_verify.status_code == 200, f"/verify failed: {r_verify.text}"
        # complete posts success (call 1 → success)
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/complete",
            headers={**setup["qa_headers"], "Idempotency-Key": f"idem-complete-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    assert mock_route.call_count == 2
    body = json.loads(mock_route.calls[-1].request.content)
    assert body["state"] == "success"
    assert body["description"] == "Completed"


# AC3: reject (→ in_progress) posts state=failure
@respx.mock
async def test_rejected_posts_failure_status(setup):
    expected_url = f"https://api.github.com/repos/{_TEST_REPO}/statuses/{_TEST_SHA}"
    mock_route = respx.post(expected_url).mock(return_value=Response(201, json={}))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # submit_review advances ticket to in_review (call 0 → pending)
        await client.post(
            f"/tickets/{setup['ticket_id']}/submit_review",
            json={"commit_sha": _TEST_SHA},
            headers={**setup["dev_headers"], "Idempotency-Key": f"idem-submit-{setup['ticket_id']}"},
        )
        # reject posts failure (call 1 → failure)
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/reject",
            json={"comment": "needs fix"},
            headers={**setup["qa_headers"], "Idempotency-Key": f"idem-reject-{setup['ticket_id']}"},
        )
    assert resp.status_code == 200

    assert mock_route.call_count == 2
    body = json.loads(mock_route.calls[-1].request.content)
    assert body["state"] == "failure"


# AC4: GitHub API unavailable → ticket transition still succeeds (fail open)
@respx.mock
async def test_github_api_failure_does_not_block_transition(setup):
    expected_url = f"https://api.github.com/repos/{_TEST_REPO}/statuses/{_TEST_SHA}"
    respx.post(expected_url).mock(side_effect=Exception("network error"))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{setup['ticket_id']}/submit_review",
            json={"commit_sha": _TEST_SHA},
            headers={**setup["dev_headers"], "Idempotency-Key": f"idem-submit-{setup['ticket_id']}"},
        )
    # Transition must succeed despite the GitHub API failing
    assert resp.status_code == 200
    assert resp.json()["status"] == "in_review"
