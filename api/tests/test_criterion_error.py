"""SCRUM-090 — distinguir "target no resuelve" de "test falla".

pytest sale con 4 (error de uso) y 5 (ningún test recolectado) cuando el criterio
está mal definido. Colapsar eso a passed=False registra el criterio como fallido y
esconde el problema real: es lo que pasó con SCRUM-076 en el Sprint 16.1, donde los
4 targets declarados no resolvían y nadie se enteró hasta la re-review.

El AC de la ruta HTTP se prueba por la ruta, no llamando al usecase.
"""
from __future__ import annotations

import subprocess
import uuid

import psycopg2
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.criterion_executor import (
    STATUS_ERROR,
    STATUS_FAILED,
    STATUS_PASSED,
    execute,
)
from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "crit-err"


# ── AC1 / AC2 / AC4: clasificación por exit code ──────────────────────────────

@pytest.mark.no_db
def test_no_tests_collected_is_error(tmp_path):
    """Un archivo .py sin tests da exit 5 → error, no 'el criterio no se cumple'."""
    (tmp_path / "test_empty.py").write_text("x = 1\n")

    result = execute("pytest", "test_empty.py", cwd=str(tmp_path))

    assert result.status == STATUS_ERROR, (
        f"exit 5 (ningún test recolectado) debe ser '{STATUS_ERROR}', "
        f"no '{result.status}'.\nOutput:\n{result.output}"
    )
    assert result.error_reason is not None
    assert "exit 5" in result.error_reason
    assert result.passed is False


@pytest.mark.no_db
def test_usage_error_is_error(tmp_path):
    """Un nodo inexistente dentro de un archivo real da exit 4 → error.

    Este es exactamente el caso de SCRUM-076 en el 16.1: el archivo existía pero el
    nombre del test declarado en el criterio no.
    """
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")

    result = execute("pytest", "test_ok.py::test_nope", cwd=str(tmp_path))

    assert result.status == STATUS_ERROR, (
        f"exit 4 (error de uso) debe ser '{STATUS_ERROR}', "
        f"no '{result.status}'.\nOutput:\n{result.output}"
    )
    assert result.error_reason is not None
    assert "exit 4" in result.error_reason
    assert result.passed is False


@pytest.mark.no_db
def test_real_failure_is_failed_not_error(tmp_path):
    """Un test que corre y falla (exit 1) sigue siendo failed, no error."""
    (tmp_path / "test_bad.py").write_text(
        'def test_bad():\n    assert False, "falla a proposito"\n'
    )

    result = execute("pytest", "test_bad.py", cwd=str(tmp_path))

    assert result.status == STATUS_FAILED, (
        f"exit 1 debe ser '{STATUS_FAILED}', no '{result.status}'"
    )
    assert result.error_reason is None
    assert result.passed is False

    # Y el caso verde sigue siendo passed.
    (tmp_path / "test_good.py").write_text("def test_good():\n    assert True\n")
    ok = execute("pytest", "test_good.py", cwd=str(tmp_path))
    assert ok.status == STATUS_PASSED
    assert ok.passed is True


# ── AC3: la ruta HTTP responde 422 "criterio mal definido" ────────────────────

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

    submit_review queda a cargo del test: desde SCRUM-082, /verify exige que el
    HEAD real del worktree coincida con el commit_sha enviado, así que ese commit
    tiene que salir de un repo git real creado con el contenido del test.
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
            json={"id": ticket_id, "type": "story", "title": "criterio mal definido"},
            headers={**dev_headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
        )
        assert resp.status_code == 201, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": dev["id"]},
            headers={**dev_headers, "Idempotency-Key": f"idem-claim-{ticket_id}"},
        )
        assert resp.status_code == 200, resp.text

    yield {"ticket_id": ticket_id, "dev_headers": dev_headers, "rev_headers": rev_headers}
    _cleanup()


def _git_repo(path, filename: str, content: str) -> str:
    """Crear un repo git real y descartable en *path* con un archivo; devuelve su HEAD."""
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


def _insert_criterion(ticket_id: str, target: str) -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO acceptance_criteria (ticket_id, description, runner, target) "
                "VALUES (%s, %s, 'pytest', %s)",
                (ticket_id, "criterio con target que no resuelve", target),
            )
        conn.commit()
    finally:
        conn.close()


async def test_verify_route_returns_422_on_bad_criterion(ctx, tmp_path, monkeypatch):
    """POST /tickets/{id}/verify → 422 "criterio mal definido" cuando el target no resuelve.

    Se prueba por la ruta HTTP: el worktree lo resuelve la ruta desde WORKTREES_ROOT.
    """
    ticket_id = ctx["ticket_id"]

    worktree = tmp_path / ticket_id
    commit_sha = _git_repo(worktree, "test_ok.py", "def test_ok():\n    assert True\n")
    monkeypatch.setenv("WORKTREES_ROOT", str(tmp_path))

    # El archivo existe pero el nodo no: pytest sale con 4.
    _insert_criterion(ticket_id, "test_ok.py::test_que_no_existe")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": commit_sha},
            headers={**ctx["dev_headers"], "Idempotency-Key": f"idem-submit-{ticket_id}"},
        )
        assert resp.status_code == 200, resp.text

        resp = await client.post(
            f"/tickets/{ticket_id}/verify",
            headers={**ctx["rev_headers"], "Idempotency-Key": f"idem-verify-{ticket_id}"},
        )

    assert resp.status_code == 422, (
        f"un criterio que no resuelve debe dar 422, no {resp.status_code}: {resp.text}"
    )
    detail = resp.json()["detail"]
    assert detail["reason"] == "criterio mal definido"
    assert detail["criteria"][0]["status"] == STATUS_ERROR
    assert "exit 4" in detail["criteria"][0]["error_reason"]

    # El ticket NO quedó aprobado y el criterio quedó sin verificar (passed NULL),
    # no marcado como fallido.
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM tickets WHERE id = %s", (ticket_id,))
            assert cur.fetchone()[0] == "in_review"
            cur.execute("SELECT passed FROM acceptance_criteria WHERE ticket_id = %s", (ticket_id,))
            assert cur.fetchone()[0] is None, "un criterio mal definido no es un criterio fallido"
    finally:
        conn.close()
