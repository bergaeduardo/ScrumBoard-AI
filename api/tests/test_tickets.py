import subprocess
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _db_cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute("DELETE FROM acceptance_criteria WHERE ticket_id LIKE 'tkt-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'tkt-tst-%'")
            cur.execute("DELETE FROM sprints")
            cur.execute("DELETE FROM boards")
            cur.execute("DELETE FROM agents WHERE name LIKE 'tkt-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.tkt-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def tokens(client, admin_headers):
    _db_cleanup()
    tokens = []
    for _ in range(2):
        name = f"tkt-tst-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/agents",
            json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        tokens.append(resp.json()["token"])
    yield tokens
    _db_cleanup()


def _hdrs(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_ticket(client, token: str, ticket_id: str, files_touched: list[str] | None = None) -> dict:
    payload = {
        "id": ticket_id,
        "type": "story",
        "title": f"Ticket {ticket_id}",
        "files_touched": files_touched or [],
    }
    resp = await client.post(
        "/tickets",
        json=payload,
        headers={**_hdrs(token), "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_claim_collision_detection(client, tokens):
    tok_a, tok_b = tokens
    tid_a = f"tkt-tst-{uuid.uuid4().hex[:8]}"
    tid_b = f"tkt-tst-{uuid.uuid4().hex[:8]}"

    await _create_ticket(client, tok_a, tid_a, ["api/app/main.py", "api/app/models.py"])
    await _create_ticket(client, tok_a, tid_b, ["api/app/main.py", "api/app/other.py"])

    r1 = await client.post(f"/tickets/{tid_a}/claim", headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-claim-{tid_a}"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["status"] == "in_progress"

    r2 = await client.post(f"/tickets/{tid_b}/claim", headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-claim-{tid_b}"})
    assert r2.status_code == 409, r2.text


async def test_submit_review_records_commit_sha(client, tokens):
    tok_a, _ = tokens
    tid = f"tkt-tst-{uuid.uuid4().hex[:8]}"

    await _create_ticket(client, tok_a, tid, [])

    r1 = await client.post(f"/tickets/{tid}/claim", headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-claim-{tid}"})
    assert r1.status_code == 200, r1.text

    sha = "abc1234def5678901234567890123456789012ab"
    r2 = await client.post(
        f"/tickets/{tid}/submit_review",
        json={"commit_sha": sha},
        headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-submit-{tid}"},
    )
    assert r2.status_code == 200, r2.text
    data = r2.json()
    assert data["status"] == "in_review"
    assert data["commit_sha"] == sha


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


async def test_complete_review_gate(client, tokens, admin_headers, tmp_path, monkeypatch):
    tok_a, tok_b = tokens
    tid = f"tkt-tst-{uuid.uuid4().hex[:8]}"

    # /verify resuelve el worktree del ticket (SCRUM-075), exige al menos un
    # criterio (SCRUM-091) y, desde SCRUM-082, exige HEAD == commit_sha: el
    # worktree tiene que ser un repo git real.
    worktree = tmp_path / tid
    commit_sha = _git_repo(worktree, "test_ok.py", "def test_ok():\n    assert True\n")
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))

    # Create a reviewer agent for the /verify step (SCRUM-075)
    reviewer_name = f"tkt-tst-{uuid.uuid4().hex[:8]}"
    r_rev = await client.post(
        "/agents",
        json={"name": reviewer_name, "role_scrum": "reviewer", "max_budget_usd": 1.0},
        headers=admin_headers,
    )
    assert r_rev.status_code == 201, r_rev.text
    tok_reviewer = r_rev.json()["token"]

    await _create_ticket(client, tok_a, tid, [])

    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, 'criterio de humo', 'pytest', 'test_ok.py')",
                (tid,),
            )
        conn.commit()
    finally:
        conn.close()

    r1 = await client.post(f"/tickets/{tid}/claim", headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-claim-{tid}"})
    assert r1.status_code == 200, r1.text

    r2 = await client.post(
        f"/tickets/{tid}/submit_review",
        json={"commit_sha": commit_sha},
        headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-submit-{tid}"},
    )
    assert r2.status_code == 200, r2.text

    # /complete from in_review must be rejected (requires approved state — SCRUM-075)
    r_pre = await client.post(f"/tickets/{tid}/complete", headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-complete-{tid}-pre"})
    assert r_pre.status_code == 422, r_pre.text

    # reviewer /verify advances ticket to approved
    r_verify = await client.post(f"/tickets/{tid}/verify", headers={**_hdrs(tok_reviewer), "Idempotency-Key": f"idem-verify-{tid}"})
    assert r_verify.status_code == 200, r_verify.text
    assert r_verify.json()["status"] == "approved"

    # self-approval (assignee tok_a) must still be blocked
    r3 = await client.post(f"/tickets/{tid}/complete", headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-complete-{tid}-r3"})
    assert r3.status_code == 422, r3.text

    # different agent (tok_b) can complete from approved
    r4 = await client.post(f"/tickets/{tid}/complete", headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-complete-{tid}-r4"})
    assert r4.status_code == 200, r4.text
    assert r4.json()["status"] == "done"


async def test_reject_auto_blocks_at_third(client, tokens):
    tok_a, tok_b = tokens
    tid = f"tkt-tst-{uuid.uuid4().hex[:8]}"

    await _create_ticket(client, tok_a, tid, [])

    # Cycle 1: todo -> in_progress (claim) -> in_review (submit)
    r = await client.post(f"/tickets/{tid}/claim", headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-claim-{tid}"})
    assert r.status_code == 200, r.text
    r = await client.post(f"/tickets/{tid}/submit_review", json={"commit_sha": "cafebabe" * 5}, headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-submit-{tid}-01"})
    assert r.status_code == 200, r.text

    r = await client.post(f"/tickets/{tid}/reject", json={"comment": "not good"}, headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-reject-{tid}-01"})
    assert r.status_code == 200, r.text
    assert r.json()["rework_count"] == 1
    assert r.json()["status"] == "in_progress"

    # Cycle 2: already in_progress, just submit_review
    r = await client.post(f"/tickets/{tid}/submit_review", json={"commit_sha": "cafebabe" * 5}, headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-submit-{tid}-02"})
    assert r.status_code == 200, r.text

    r = await client.post(f"/tickets/{tid}/reject", json={"comment": "still bad"}, headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-reject-{tid}-02"})
    assert r.status_code == 200, r.text
    assert r.json()["rework_count"] == 2
    assert r.json()["status"] == "in_progress"

    # Cycle 3: third rejection auto-blocks
    r = await client.post(f"/tickets/{tid}/submit_review", json={"commit_sha": "cafebabe" * 5}, headers={**_hdrs(tok_a), "Idempotency-Key": f"idem-submit-{tid}-03"})
    assert r.status_code == 200, r.text

    r = await client.post(f"/tickets/{tid}/reject", json={"comment": "blocked"}, headers={**_hdrs(tok_b), "Idempotency-Key": f"idem-reject-{tid}-03"})
    assert r.status_code == 200, r.text
    assert r.json()["rework_count"] == 3
    assert r.json()["status"] == "blocked"
