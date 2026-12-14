"""SCRUM-077 (reapertura 2) — caché de idempotencia en Postgres, por actor y endpoint.

El defecto que reabre el ticket: la caché estaba en memoria (se perdía al reiniciar,
no se compartía entre workers) e indexada solo por la clave, así que otro agente que
repitiera la clave recibía la respuesta ajena.

Todo acá entra por rutas HTTP reales con dos agentes distintos.
"""
from __future__ import annotations

import uuid

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
_PREFIX = "idem-st"


def _cleanup() -> None:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM idempotency_cache WHERE key LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agent_actions WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM audit_entries WHERE resource_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM events WHERE ticket_id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM events WHERE idempotency_key LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM tickets WHERE id LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM agents WHERE name LIKE '{_PREFIX}-%'")
            cur.execute(f"DELETE FROM users  WHERE email LIKE 'agent.{_PREFIX}-%'")
        conn.commit()
    finally:
        conn.close()


async def _new_agent(client, admin_headers, suffix: str) -> dict:
    resp = await client.post(
        "/agents",
        json={
            "name": f"{_PREFIX}-{suffix}-{uuid.uuid4().hex[:6]}",
            "role_scrum": "dev",
            "max_budget_usd": 1.0,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {"id": data["id"], "headers": {"Authorization": f"Bearer {data['token']}"}}


@pytest_asyncio.fixture
async def agents(admin_headers):
    """Dos agentes distintos: A y B."""
    _cleanup()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        a = await _new_agent(client, admin_headers, "a")
        b = await _new_agent(client, admin_headers, "b")
    yield {"a": a, "b": b}
    _cleanup()


def _cache_rows(key: str) -> list[tuple]:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT key, actor, endpoint, status_code FROM idempotency_cache "
                "WHERE key = %s ORDER BY actor, endpoint",
                (key,),
            )
            return cur.fetchall()
    finally:
        conn.close()


def _event_count(ticket_id: str) -> int:
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM events WHERE ticket_id = %s", (ticket_id,))
            return cur.fetchone()[0]
    finally:
        conn.close()


# ── AC2: la respuesta queda en Postgres indexada por (clave, actor, método+ruta) ──

async def test_response_persisted_in_postgres(agents):
    a = agents["a"]
    ticket_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"
    key = f"{_PREFIX}-persist-{uuid.uuid4().hex[:8]}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "persistida en postgres"},
            headers={**a["headers"], "Idempotency-Key": key},
        )
        assert resp.status_code == 201, resp.text
        first_body = resp.json()

        # La fila está en Postgres, no en un dict del proceso.
        rows = _cache_rows(key)
        assert len(rows) == 1, f"esperaba 1 fila en idempotency_cache, hay {len(rows)}"
        row_key, actor, endpoint, status_code = rows[0]
        assert row_key == key
        assert actor == f"agent:{a['id']}", f"el actor debe estar en el índice, got {actor!r}"
        assert endpoint == "POST /tickets", f"el método+ruta debe estar en el índice, got {endpoint!r}"
        assert status_code == 201

        events_after_first = _event_count(ticket_id)

        # Replay del mismo actor en la misma ruta: misma respuesta, sin duplicar events.
        resp2 = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "persistida en postgres"},
            headers={**a["headers"], "Idempotency-Key": key},
        )
        assert resp2.status_code == 201
        assert resp2.json() == first_body, "el replay debe devolver la misma respuesta"
        assert _event_count(ticket_id) == events_after_first, "el replay no debe duplicar events"


# ── AC3: el agente B repite la clave de A y NO recibe la respuesta de A ────────

async def test_agent_b_reusing_agent_a_key_gets_own_response(agents):
    a, b = agents["a"], agents["b"]
    shared_key = f"{_PREFIX}-shared-{uuid.uuid4().hex[:8]}"
    ticket_a = f"{_PREFIX}-a-{uuid.uuid4().hex[:6]}"
    ticket_b = f"{_PREFIX}-b-{uuid.uuid4().hex[:6]}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp_a = await client.post(
            "/tickets",
            json={"id": ticket_a, "type": "story", "title": "de A"},
            headers={**a["headers"], "Idempotency-Key": shared_key},
        )
        assert resp_a.status_code == 201, resp_a.text
        assert resp_a.json()["id"] == ticket_a

        # B usa exactamente la misma clave para su propio ticket.
        resp_b = await client.post(
            "/tickets",
            json={"id": ticket_b, "type": "story", "title": "de B"},
            headers={**b["headers"], "Idempotency-Key": shared_key},
        )

    assert resp_b.status_code == 201, (
        f"B no debe romper por reusar la clave de A: {resp_b.status_code} {resp_b.text}"
    )
    body_b = resp_b.json()
    assert body_b["id"] == ticket_b, (
        f"B recibió la respuesta de A: esperaba {ticket_b}, got {body_b['id']}"
    )
    assert body_b["id"] != resp_a.json()["id"]

    # Dos entradas separadas bajo la misma clave, una por actor.
    rows = _cache_rows(shared_key)
    assert len(rows) == 2, f"esperaba una entrada por actor, hay {len(rows)}: {rows}"
    actors = {r[1] for r in rows}
    assert actors == {f"agent:{a['id']}", f"agent:{b['id']}"}

    # Y ambos tickets existen de verdad.
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM tickets WHERE id IN (%s, %s)", (ticket_a, ticket_b)
            )
            assert cur.fetchone()[0] == 2, "las dos mutaciones debieron ejecutarse"
    finally:
        conn.close()


# ── AC4: la misma clave del mismo actor en otro método+ruta no colisiona ──────

async def test_same_key_different_endpoint_does_not_collide(agents):
    a = agents["a"]
    key = f"{_PREFIX}-multi-{uuid.uuid4().hex[:8]}"
    ticket_id = f"{_PREFIX}-{uuid.uuid4().hex[:8]}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp_create = await client.post(
            "/tickets",
            json={"id": ticket_id, "type": "story", "title": "misma clave, otra ruta"},
            headers={**a["headers"], "Idempotency-Key": key},
        )
        assert resp_create.status_code == 201, resp_create.text

        # Misma clave, mismo actor, OTRA ruta: debe ejecutarse, no devolver el create.
        resp_claim = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": a["id"]},
            headers={**a["headers"], "Idempotency-Key": key},
        )

    assert resp_claim.status_code == 200, (
        f"la misma clave en otra ruta no debe colisionar: {resp_claim.status_code} {resp_claim.text}"
    )
    assert resp_claim.json()["status"] == "in_progress", (
        "el claim debió ejecutarse, no devolver la respuesta cacheada del create"
    )

    rows = _cache_rows(key)
    assert len(rows) == 2, f"esperaba una entrada por endpoint, hay {len(rows)}: {rows}"
    endpoints = {r[2] for r in rows}
    assert endpoints == {"POST /tickets", f"POST /tickets/{ticket_id}/claim"}
