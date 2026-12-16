"""SCRUM-075 (reapertura 2) — /verify conectado de verdad, por la ruta HTTP.

El defecto que reabre el ticket: la ruta `POST /tickets/{id}/verify` nunca pasaba
`worktree_path` a `svc.verify()`, así que por HTTP aprobaba sin ejecutar ningún
criterio. Los tests anteriores llamaban al usecase con `worktree_path="/fake/path"`,
un parámetro que la ruta jamás pasaba: no probaban el criterio.

Todo acá entra por la ruta HTTP, con un worktree temporal real y tests de verdad.
"""
from __future__ import annotations

import subprocess
import uuid

import psycopg2
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "vrf-rt"

_PASSING_TEST = "def test_criterio_verde():\n    assert True\n"
_FAILING_TEST = 'def test_criterio_rojo():\n    assert False, "el criterio no se cumple"\n'


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM acceptance_criteria WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agent_actions WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM audit_entries WHERE resource_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM events WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM users  WHERE email LIKE 'agent.{_PREFIX}-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def ctx(admin_headers):
    """Dev + reviewer + ticket claimado (`in_progress`), listo para submit_review + /verify.

    El commit_sha real (SCRUM-082: /verify exige HEAD del worktree == commit_sha)
    depende del contenido que cada test necesita, así que submit_review queda a
    cargo de cada test, no de este fixture compartido.
    """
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
            json={"id": ticket_id, "type": "story", "title": "verify por la ruta"},
            headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": dev["id"]},
            headers={**dev_headers, "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        assert resp.status_code == 200, resp.text

    yield {
        "ticket_id": ticket_id,
        "dev_id": dev["id"],
        "dev_headers": dev_headers,
        "rev_headers": rev_headers,
    }
    _cleanup()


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


async def _submit_review(client, ticket_id: str, dev_headers: dict, commit_sha: str):
    resp = await client.post(
        f"/tickets/{ticket_id}/submit_review",
        json={"commit_sha": commit_sha},
        headers={**dev_headers, "Idempotency-Key": f"idem-submit-{ticket_id}"},
    )
    assert resp.status_code == 200, resp.text


def _insert_criterion(ticket_id: str, target: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, %s, 'pytest', %s)",
                (ticket_id, f"criterio {target}", target),
            )
        conn.commit()
    finally:
        conn.close()


def _ticket_status(ticket_id: str) -> str:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (ticket_id,))
            return cur.fetchone()[0]
    finally:
        conn.close()


def _criteria_rows(ticket_id: str) -> list[tuple]:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT passed, output_digest, commit_sha_verified, verified_by "
                "FROM acceptance_criteria WHERE ticket_id = %s",
                (ticket_id,),
            )
            return cur.fetchall()
    finally:
        conn.close()


# ── AC1: worktree inexistente → 409, sin aprobar ──────────────────────────────

async def test_verify_409_when_worktree_missing(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    # WORKTREES_ROOT existe pero el worktree del ticket no.
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id, "test_criterio.py")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _submit_review(client, ticket_id, ctx["dev_headers"], "abc123" + "0" * 34)

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 409, f"esperaba 409, got {resp.status_code}: {resp.text}"
    assert "worktree no disponible" in str(resp.json()["detail"])

    # Nunca aprueba sin ejecutar, y no tocó el criterio.
    assert _ticket_status(ticket_id) == "in_review"
    passed, digest, sha_verified, verified_by = _criteria_rows(ticket_id)[0]
    assert passed is None and digest is None and sha_verified is None and verified_by is None


# ── AC2: criterio verde → 200 approved, y /complete funciona ──────────────────

async def test_verify_passing_criterion_approves_and_complete_works(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    commit_sha = _git_repo(worktree, "test_criterio.py", _PASSING_TEST)
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id, "test_criterio.py")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _submit_review(client, ticket_id, ctx["dev_headers"], commit_sha)

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )
        assert resp.status_code == 200, f"criterio verde debe aprobar: {resp.text}"
        assert resp.json()["status"] == "approved"

        # El resultado quedó persistido con el commit del ticket.
        passed, digest, sha_verified, _ = _criteria_rows(ticket_id)[0]
        assert passed is True
        assert digest is not None and len(digest) == 64
        assert sha_verified == commit_sha

        # Y recién ahora /complete funciona (el reviewer no es el assignee).
        resp = await client.post(
            f"/tickets/{ticket_id}/complete",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-complete-{ticket_id}"},
        )
        assert resp.status_code == 200, f"complete debe funcionar tras verify verde: {resp.text}"

    assert _ticket_status(ticket_id) == "done"


# ── AC3: criterio rojo → 409 + resultados persistidos, y /complete falla ──────

async def test_verify_failing_criterion_409_and_persists(ctx, tmp_path, monkeypatch):
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    commit_sha = _git_repo(worktree, "test_criterio.py", _FAILING_TEST)
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    _insert_criterion(ticket_id, "test_criterio.py")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _submit_review(client, ticket_id, ctx["dev_headers"], commit_sha)

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )
        assert resp.status_code == 409, f"criterio rojo debe dar 409, got {resp.status_code}: {resp.text}"
        detail = resp.json()["detail"]
        assert detail["reason"] == "criteria_failed"
        assert detail["criteria"][0]["status"] == "failed"

        # Lo que importa del ticket: los resultados NO se pierden en el rollback.
        passed, digest, sha_verified, verified_by = _criteria_rows(ticket_id)[0]
        assert passed is False, "passed=False debe quedar guardado pese al 409"
        assert digest is not None and len(digest) == 64, "output_digest debe quedar guardado"
        assert sha_verified == commit_sha
        assert verified_by is not None

        assert _ticket_status(ticket_id) == "in_review"

        # Y /complete falla: el ticket nunca llegó a approved.
        resp = await client.post(
            f"/tickets/{ticket_id}/complete",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-complete-{ticket_id}"},
        )
        assert resp.status_code != 200, "complete no puede funcionar con un criterio fallido"
        assert resp.status_code == 422

    assert _ticket_status(ticket_id) != "done"


# ── AC4: un ticket_id que escape de WORKTREES_ROOT es rechazado ───────────────

@pytest.mark.no_db
@pytest.mark.parametrize("escaping_id", ["../fuera", "../../etc", "..", "/abs/oluto"])
def test_worktree_path_traversal_rejected(escaping_id, tmp_path, monkeypatch):
    """`resolve_worktree` es lo que la ruta llama con el ticket_id del path.

    Un id que se resuelva fuera de la raíz debe ser rechazado antes de ejecutar nada,
    incluso si ese directorio existe.
    """
    from app.usecases.verification import WorktreeUnavailableError, resolve_worktree

    root = tmp_path / "worktrees"
    root.mkdir()
    # Un directorio hermano real, fuera de la raíz: el guard no depende de que no exista.
    (tmp_path / "fuera").mkdir()
    monkeypatch.setenv("WORKTREES_ROOT", str(root))

    with pytest.raises(WorktreeUnavailableError):
        resolve_worktree(escaping_id)

    # Y el caso legítimo sí resuelve.
    (root / "SCRUM-001").mkdir()
    assert resolve_worktree("SCRUM-001").endswith("SCRUM-001")


# ── SCRUM-091 AC1: ticket sin criterios → 422, no aprueba sin ejecutar nada ───

async def test_verify_422_when_no_criteria(ctx, tmp_path, monkeypatch):
    """Un ticket sin ningún AcceptanceCriterion no debe poder aprobarse por /verify.

    Aprobar sin criterios sería la misma falla de origen (aprobar sin ejecutar),
    solo que disfrazada de "no hay nada que ejecutar".
    """
    ticket_id = ctx["ticket_id"]
    worktree = tmp_path / ticket_id
    commit_sha = _git_repo(worktree, "placeholder.txt", "sin criterios\n")
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))
    # Deliberadamente sin _insert_criterion: el ticket no tiene ningún AC.

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _submit_review(client, ticket_id, ctx["dev_headers"], commit_sha)

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 422, f"sin criterios debe dar 422, got {resp.status_code}: {resp.text}"
    assert _ticket_status(ticket_id) == "in_review", "nunca debe aprobar sin ejecutar nada"


# ── SCRUM-091 AC2: /verify aplica review_gate (actor == assignee) ────────────

async def test_verify_rejects_self_review(admin_headers, tmp_path, monkeypatch):
    """El mismo agente que es assignee del ticket no puede verificarlo, aunque
    tenga rol reviewer: /verify aplica actor != assignee igual que /complete.
    """
    _cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/agents",
            json={"name": f"{_PREFIX}-self-{uuid.uuid4().hex[:6]}", "role_scrum": "reviewer", "max_budget_usd": 1.0},
            headers=admin_headers,
        )
        assert resp.status_code == 201, resp.text
        reviewer = resp.json()
        headers = {"Authorization": f"Bearer {reviewer['token']}"}

        ticket_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
        resp = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "self review"},
            headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": reviewer["id"]},
            headers={**headers, "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        assert resp.status_code == 200, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": "a" * 40},
            headers={**headers, "Idempotency-Key": f"idem-submit-{ticket_id}"},
        )
        assert resp.status_code == 200, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**headers, "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 422, f"self-review debe dar 422, got {resp.status_code}: {resp.text}"
    assert _ticket_status(ticket_id) == "in_review"
    _cleanup()
