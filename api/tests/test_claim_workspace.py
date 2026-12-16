"""SCRUM-082 (ampliado) — claim asigna rama/worktree/puerto; verify exige HEAD
limpio y == commit_sha.

Todo por la ruta HTTP real. Los tests de HEAD/dirty crean su propio repo git
descartable en tmp_path (no dependen de ningún worktree enlazado al repo real).
"""
from __future__ import annotations

import subprocess
import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "cwk-tst"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM acceptance_criteria WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM events WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM users  WHERE email LIKE 'agent.{_PREFIX}-%'")
        conn.commit()
    finally:
        conn.close()


def _git_repo(path) -> None:
    """Crear un repo git real y descartable en *path*, con un commit inicial."""
    path.mkdir(parents=True, exist_ok=True)
    def run(*args):
        return subprocess.run(args, cwd=str(path), capture_output=True, text=True, check=True)
    run("git", "init", "-q")
    run("git", "config", "user.email", "test@example.com")
    run("git", "config", "user.name", "test")
    (path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    run("git", "add", "-A")
    run("git", "commit", "-q", "-m", "initial")


def _head(path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def _insert_criterion(ticket_id: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, 'criterio de humo', 'pytest', 'test_ok.py')",
                (ticket_id,),
            )
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def ctx(admin_headers):
    _cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/agents",
            json={"name": f"{_PREFIX}-dev-{uuid.uuid4().hex[:6]}", "role_scrum": "dev", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201, resp.text
        dev = resp.json()
        dev_headers = {"Authorization": f"Bearer {dev['token']}"}

        resp = await client.post(
            "/agents",
            json={"name": f"{_PREFIX}-rev-{uuid.uuid4().hex[:6]}", "role_scrum": "reviewer", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201, resp.text
        rev = resp.json()
        rev_headers = {"Authorization": f"Bearer {rev['token']}"}

        ticket_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "claim workspace"},
            headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201, resp.text

    yield {
        "ticket_id": ticket_id, "dev_id": dev["id"], "dev_headers": dev_headers, "rev_headers": rev_headers,
    }
    _cleanup()


# ── AC1: claim guarda branch_name y assigned_port ─────────────────────────────

async def test_claim_sets_branch_and_port(ctx):
    ticket_id = ctx["ticket_id"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": ctx["dev_id"]},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["branch_name"] == f"feat/{ticket_id}-claim-workspace", data["branch_name"]
    assert isinstance(data["assigned_port"], int)
    assert 9000 <= data["assigned_port"] < 10000


# ── AC2: complete libera el puerto ────────────────────────────────────────────

async def test_complete_releases_workspace(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    _git_repo(worktree)
    commit_sha = _head(worktree)
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_claim = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": ctx["dev_id"]},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        assert r_claim.status_code == 200, r_claim.text
        assigned_port = r_claim.json()["assigned_port"]
        assert isinstance(assigned_port, int)

        r_submit = await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": commit_sha},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-submit-{ticket_id}"},
        )
        assert r_submit.status_code == 200, r_submit.text

        r_verify = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )
        assert r_verify.status_code == 200, r_verify.text

        r_complete = await client.post(
            f"/tickets/{ticket_id}/complete",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-complete-{ticket_id}"},
        )
        assert r_complete.status_code == 200, r_complete.text

    assert r_complete.json()["assigned_port"] is None, "complete debe liberar el puerto"


# ── AC3: verify rechaza si el HEAD del worktree != ticket.commit_sha ─────────

async def test_verify_rejects_stale_worktree_head(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    _git_repo(worktree)
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": ctx["dev_id"]},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        # commit_sha NO coincide con el HEAD real del worktree.
        await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": "deadbeef" * 5},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-submit-{ticket_id}"},
        )

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 409, f"HEAD distinto debe dar 409, got {resp.status_code}: {resp.text}"
    assert resp.json()["detail"]["reason"] == "stale_worktree"

    # No ejecutó nada: el criterio sigue sin verificar.
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT passed FROM acceptance_criteria WHERE ticket_id = %s", (ticket_id,))
            assert cur.fetchone()[0] is None
    finally:
        conn.close()


# ── AC4: verify rechaza si el worktree tiene cambios sin commitear ───────────

async def test_verify_rejects_dirty_worktree(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    _git_repo(worktree)
    commit_sha = _head(worktree)
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id)

    # Ensuciar el worktree después del commit.
    (worktree / "scratch.txt").write_text("cambio sin commitear")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": ctx["dev_id"]},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": commit_sha},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-submit-{ticket_id}"},
        )

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 409, f"worktree sucio debe dar 409, got {resp.status_code}: {resp.text}"
    assert resp.json()["detail"]["reason"] == "dirty_worktree"
