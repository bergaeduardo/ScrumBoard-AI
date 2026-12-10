import uuid
from unittest.mock import patch

import psycopg2
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.adapters.db import DATABASE_URL
from app.main import app

_SYNC_DSN = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


def _cleanup():
    conn = psycopg2.connect(_SYNC_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM agent_actions WHERE ticket_id LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM events WHERE ticket_id LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM tickets WHERE id LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM sprints WHERE goal LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM boards WHERE name LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM agents WHERE name LIKE 'sub-tst-%'")
            cur.execute("DELETE FROM users  WHERE email LIKE 'agent.sub-tst-%'")
        conn.commit()
    finally:
        conn.close()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def setup(client, admin_headers):
    _cleanup()

    name = f"sub-tst-{uuid.uuid4().hex[:8]}"
    resp = await client.post(
        "/agents", json={"name": name, "role_scrum": "dev", "max_budget_usd": 1.0}, headers=admin_headers
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    agent_id = resp.json()["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create board and sprint
    board_resp = await client.post(
        "/boards", json={"name": f"sub-tst-board-{uuid.uuid4().hex[:6]}"}, headers=headers
    )
    assert board_resp.status_code == 201
    board_id = board_resp.json()["id"]

    sprint_resp = await client.post(
        f"/boards/{board_id}/sprints",
        json={
            "name": f"sub-tst-sprint-{uuid.uuid4().hex[:6]}",
            "start_date": "2026-01-01",
            "end_date": "2026-01-14",
        },
        headers=headers,
    )
    assert sprint_resp.status_code == 201
    sprint_id = sprint_resp.json()["id"]

    yield {
        "client": client, "headers": headers,
        "agent_id": agent_id, "board_id": board_id, "sprint_id": sprint_id,
    }
    _cleanup()


async def _make_ticket(client, headers, ticket_id: str, sprint_id: int, files: list[str] | None = None):
    resp = await client.post(
        "/tickets",
        json={
            "id": ticket_id,
            "type": "feat",
            "title": f"Ticket {ticket_id}",
            "sprint_id": sprint_id,
            "files_touched": files or [],
        },
        headers={**headers, "Idempotency-Key": f"idem-create-{ticket_id}"},
    )
    assert resp.status_code == 201


async def test_subscribe_receives_claimed_event(setup):
    """Claiming a ticket publishes ticket_claimed to the board channel."""
    ctx = setup
    client, headers, _board_id, sprint_id = (
        ctx["client"], ctx["headers"], ctx["board_id"], ctx["sprint_id"]
    )

    ticket_id = f"sub-tst-{uuid.uuid4().hex[:8]}"
    await _make_ticket(client, headers, ticket_id, sprint_id)

    published = []

    async def _mock_publish(bid, event_type, payload):
        published.append({"board_id": bid, "event_type": event_type, **payload})

    with patch("app.adapters.event_bus.publish_board_event", side_effect=_mock_publish):
        resp = await client.post(f"/tickets/{ticket_id}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{ticket_id}"})
        assert resp.status_code == 200

    assert any(e["event_type"] == "ticket_claimed" and e["ticket_id"] == ticket_id for e in published)


async def test_event_payload_fields(setup):
    """ticket_claimed events include event_type, ticket_id, actor_id."""
    ctx = setup
    client, headers, _board_id, sprint_id, agent_id = (
        ctx["client"], ctx["headers"], ctx["board_id"], ctx["sprint_id"], ctx["agent_id"]
    )

    ticket_id = f"sub-tst-{uuid.uuid4().hex[:8]}"
    await _make_ticket(client, headers, ticket_id, sprint_id)

    published = []

    async def _mock_publish(bid, event_type, payload):
        published.append({"board_id": bid, "event_type": event_type, **payload})

    with patch("app.adapters.event_bus.publish_board_event", side_effect=_mock_publish):
        await client.post(f"/tickets/{ticket_id}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{ticket_id}"})

    claimed = next(e for e in published if e["event_type"] == "ticket_claimed")
    assert "event_type" in claimed
    assert "ticket_id" in claimed
    assert "actor_id" in claimed
    assert claimed["actor_id"] == agent_id


async def test_subscription_scoped_to_board(setup):
    """publish_board_event is called with the ticket's board_id, not a global channel."""
    ctx = setup
    client, headers, board_id, sprint_id = (
        ctx["client"], ctx["headers"], ctx["board_id"], ctx["sprint_id"]
    )

    ticket_id = f"sub-tst-{uuid.uuid4().hex[:8]}"
    await _make_ticket(client, headers, ticket_id, sprint_id)

    published_board_ids = []

    async def _mock_publish(bid, event_type, payload):
        published_board_ids.append(bid)

    with patch("app.adapters.event_bus.publish_board_event", side_effect=_mock_publish):
        await client.post(f"/tickets/{ticket_id}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{ticket_id}"})

    assert board_id in published_board_ids
    # All events should be for the correct board
    assert all(bid == board_id for bid in published_board_ids)


async def test_conflict_event_published_to_sse(setup):
    """A blocked claim (409) publishes ticket_conflict to the board channel."""
    ctx = setup
    client, headers, _board_id, sprint_id = (
        ctx["client"], ctx["headers"], ctx["board_id"], ctx["sprint_id"]
    )

    t1 = f"sub-tst-{uuid.uuid4().hex[:8]}"
    t2 = f"sub-tst-{uuid.uuid4().hex[:8]}"
    await _make_ticket(client, headers, t1, sprint_id, ["api/app/domain/models.py"])
    await _make_ticket(client, headers, t2, sprint_id, ["api/app/domain/models.py"])

    published = []

    async def _mock_publish(bid, event_type, payload):
        published.append({"board_id": bid, "event_type": event_type, **payload})

    with patch("app.adapters.event_bus.publish_board_event", side_effect=_mock_publish):
        resp1 = await client.post(f"/tickets/{t1}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t1}"})
        assert resp1.status_code == 200

        resp2 = await client.post(f"/tickets/{t2}/claim", headers={**headers, "Idempotency-Key": f"idem-claim-{t2}"})
        assert resp2.status_code == 409

    assert any(e["event_type"] == "ticket_conflict" for e in published)
