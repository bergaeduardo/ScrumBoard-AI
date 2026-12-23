import os
import sys
import uuid
from pathlib import Path

import pytest
import respx
import httpx

# SCRUM-092: las pruebas "reales" de este archivo corren la app FastAPI real
# de api/ vía ASGI (sin socket de red, pero con código genuino: rutas,
# usecases y Postgres real) en lugar de respx. Requiere api/ instalado en el
# mismo entorno (ver ci.yml, job mcp-server-tests) y DB_URL/REDIS_URL/
# SECRET_KEY apuntando a una base real.
_API_DIR = Path(__file__).resolve().parents[2] / "api"
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

_REAL_PREFIX = "mcp092-"

# ci.yml corre tests/ en 2 jobs: mcp-server-tests (api/[dev] instalado +
# postgres/redis reales — ver pasos ahí) y mcp-server-smoke (entorno liviano,
# sin api/ ni DB, pensado para un smoke test rápido con respx). Los 2 tests
# reales de este archivo necesitan DB_URL real; se saltan explícitamente en
# el entorno liviano en vez de romper ese job entero.
_REQUIRES_REAL_API = pytest.mark.skipif(
    not os.environ.get("DB_URL"),
    reason="requiere DB_URL (Postgres real) + api/ instalado — ver job mcp-server-tests en ci.yml",
)


def _real_make_client():
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
    )


async def _seed_admin_token() -> str:
    import hashlib
    import secrets

    import psycopg2

    from app.adapters.db import DATABASE_URL

    sync_dsn = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    raw_token = secrets.token_hex(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    conn = psycopg2.connect(sync_dsn)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agents WHERE name = %s", (f"{_REAL_PREFIX}admin",))
            cur.execute(
                "INSERT INTO agents (name, role_scrum, token_hash, is_admin) "
                "VALUES (%s, %s, %s, TRUE)",
                (f"{_REAL_PREFIX}admin", "admin", token_hash),
            )
        conn.commit()
    finally:
        conn.close()
    return raw_token


def _real_db_cleanup() -> None:
    import psycopg2

    from app.adapters.db import DATABASE_URL

    sync_dsn = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    conn = psycopg2.connect(sync_dsn)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM events")
            cur.execute(f"DELETE FROM acceptance_criteria WHERE ticket_id LIKE '{_REAL_PREFIX}%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_REAL_PREFIX}%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_REAL_PREFIX}%'")
        conn.commit()
    finally:
        conn.close()


async def _seed_dev_and_qa_tokens(admin_token: str) -> tuple[str, str]:
    from httpx import ASGITransport, AsyncClient
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        r = await http.post(
            "/agents",
            json={"name": f"{_REAL_PREFIX}dev-{uuid.uuid4().hex[:8]}", "role_scrum": "dev", "max_budget_usd": 1.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 201, r.text
        dev_token = r.json()["token"]

        r = await http.post(
            "/agents",
            json={"name": f"{_REAL_PREFIX}qa-{uuid.uuid4().hex[:8]}", "role_scrum": "reviewer", "max_budget_usd": 1.0},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert r.status_code == 201, r.text
        qa_token = r.json()["token"]
    return dev_token, qa_token


@pytest.mark.asyncio
async def test_server_starts_and_lists_tools():
    from server import mcp

    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert len(tools) == 18
    assert {
        "list_boards",
        "list_tickets",
        "claim_ticket",
        "submit_review_ticket",
        "complete_ticket",
        "reject_ticket",
    }.issubset(tool_names)


@pytest.mark.asyncio
@respx.mock
async def test_list_tickets_filtered_by_status():
    from tools.tickets import list_tickets

    mock_tickets = [
        {"id": "SCRUM-001", "status": "in_progress", "assignee_id": 2},
        {"id": "SCRUM-002", "status": "in_progress", "assignee_id": 3},
    ]
    respx.get("http://localhost:8000/boards/1/tickets").mock(
        return_value=httpx.Response(200, json=mock_tickets)
    )

    result = await list_tickets(board_id=1, status="in_progress")

    assert len(result) == 2
    assert all(t["status"] == "in_progress" for t in result)


@pytest.mark.asyncio
@respx.mock
async def test_claim_ticket_calls_api():
    from tools.tickets import claim_ticket

    ticket_id = "SCRUM-005"
    updated_ticket = {"id": ticket_id, "status": "in_progress"}

    claim_route = respx.post(f"http://localhost:8000/tickets/{ticket_id}/claim").mock(
        return_value=httpx.Response(200, json=updated_ticket)
    )

    result = await claim_ticket(ticket_id)

    assert claim_route.called
    assert result["id"] == ticket_id


@pytest.mark.asyncio
@respx.mock
async def test_complete_blocked_by_review_gate():
    from tools.tickets import complete_ticket

    ticket_id = "SCRUM-007"

    respx.post(f"http://localhost:8000/tickets/{ticket_id}/complete").mock(
        return_value=httpx.Response(422, json={"detail": "Ticket must be in 'approved' state before completing. Use /verify first."})
    )

    with pytest.raises(httpx.HTTPStatusError):
        await complete_ticket(ticket_id)


@_REQUIRES_REAL_API
@pytest.mark.asyncio
async def test_transition_tools_call_real_endpoints(monkeypatch):
    """SCRUM-092: submit_review_ticket, complete_ticket y reject_ticket deben
    llamar a sus rutas reales (/submit_review, /complete, /reject), no a
    /transition con un `action` que la API nunca entendió. Prueba contra la
    app FastAPI real (ASGI, Postgres real) y confirma que el ticket cambia de
    estado de verdad en la base — no un mock que devuelva lo que se le pida.
    """
    import tools.tickets as tt

    monkeypatch.setattr(tt, "_make_client", _real_make_client)
    admin_token = await _seed_admin_token()
    ticket_id = f"{_REAL_PREFIX}{uuid.uuid4().hex[:8]}"
    commit_sha = "deadbeef0000000000000000000000000000000"
    try:
        dev_token, qa_token = await _seed_dev_and_qa_tokens(admin_token)

        monkeypatch.setenv("AGENT_TOKEN", dev_token)
        await tt.create_ticket(ticket_id, "chore", "MCP real endpoint test")
        await tt.claim_ticket(ticket_id)
        await tt.submit_review_ticket(ticket_id, commit_sha=commit_sha)

        ticket = await tt.get_ticket(ticket_id)
        assert ticket["status"] == "in_review", (
            f"submit_review_ticket no movió el ticket a in_review (quedó en "
            f"{ticket['status']!r}) — ¿sigue llamando a /transition?"
        )
        assert ticket["commit_sha"] == commit_sha

        monkeypatch.setenv("AGENT_TOKEN", qa_token)
        await tt.reject_ticket(ticket_id, comment="rework needed")

        ticket = await tt.get_ticket(ticket_id)
        assert ticket["status"] == "in_progress", (
            f"reject_ticket no devolvió el ticket a in_progress (quedó en "
            f"{ticket['status']!r}) — ¿sigue llamando a /transition?"
        )
        assert ticket["rework_count"] == 1

        monkeypatch.setenv("AGENT_TOKEN", dev_token)
        await tt.submit_review_ticket(ticket_id, commit_sha=commit_sha)

        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            await tt.complete_ticket(ticket_id)
        response = exc_info.value.response
        # Este mensaje de dominio solo lo produce /complete real; /transition
        # con el payload viejo fallaba con un 422 genérico de validación de
        # Pydantic por el campo `status` ausente, no con este texto.
        assert response.status_code == 422
        assert "Use /verify first" in response.json()["detail"]
    finally:
        _real_db_cleanup()


@_REQUIRES_REAL_API
@pytest.mark.asyncio
async def test_verify_ticket_calls_verify_endpoint(monkeypatch):
    """SCRUM-092: verify_ticket debe llamar a POST /tickets/{id}/verify (y
    ejecutar los criterios de verdad), no a un GET de solo lectura. El 409
    real tiene 2 formas posibles según el entorno, ambas genuinas:
    - claim_ticket logra crear un worktree git real (SCRUM-082, best-effort:
      necesita WORKTREES_ROOT/.git escribibles) y, con un commit_sha falso,
      /verify detecta HEAD real del worktree ≠ ticket.commit_sha ->
      `stale_worktree` (dict).
    - claim_ticket no pudo crear el worktree (p. ej. CI, sin WORKTREES_ROOT
      preexistente) -> /verify no encuentra ningún worktree -> "worktree no
      disponible" (string).
    Lo que prueba el fix en ambos casos: una respuesta real derivada de lógica
    de git/worktree, algo que el viejo GET de solo lectura jamás producía
    (siempre devolvía 200 sin tocar nada).
    """
    import tools.tickets as tt

    monkeypatch.setattr(tt, "_make_client", _real_make_client)
    admin_token = await _seed_admin_token()
    ticket_id = f"{_REAL_PREFIX}{uuid.uuid4().hex[:8]}"
    try:
        dev_token, qa_token = await _seed_dev_and_qa_tokens(admin_token)

        monkeypatch.setenv("AGENT_TOKEN", dev_token)
        await tt.create_ticket(ticket_id, "chore", "MCP verify endpoint test")
        await tt.claim_ticket(ticket_id)
        await tt.submit_review_ticket(
            ticket_id, commit_sha="deadbeef0000000000000000000000000000000"
        )

        monkeypatch.setenv("AGENT_TOKEN", qa_token)
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            await tt.verify_ticket(ticket_id)
        response = exc_info.value.response
        assert response.status_code == 409
        detail = response.json()["detail"]
        is_stale_worktree = isinstance(detail, dict) and detail.get("reason") == "stale_worktree"
        is_worktree_unavailable = isinstance(detail, str) and "worktree" in detail.lower()
        assert is_stale_worktree or is_worktree_unavailable, (
            "se esperaba un 409 real de lógica de worktree (stale_worktree o worktree no "
            f"disponible), se obtuvo: {detail!r}"
        )
    finally:
        _real_db_cleanup()
