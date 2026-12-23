import asyncio
import os
import time
import uuid

import httpx


def _make_client() -> httpx.AsyncClient:
    # /verify ejecuta los acceptance criteria de verdad (subprocess pytest por
    # cada uno); el timeout default de httpx (5s) corta esa llamada antes de
    # que termine. 120s cubre una suite de criterios normal sin bloquear
    # indefinidamente si el server realmente no responde.
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
        timeout=120.0,
    )


def _idempotency_headers() -> dict:
    """Generate a fresh Idempotency-Key header for every mutation."""
    return {"Idempotency-Key": str(uuid.uuid4())}


async def list_tickets(board_id: int, status: str | None = None) -> list[dict]:
    params: dict = {}
    if status is not None:
        params["status"] = status
    async with _make_client() as client:
        r = await client.get(f"/boards/{board_id}/tickets", params=params)
        r.raise_for_status()
        return r.json()


async def claim_ticket(ticket_id: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()


async def submit_review_ticket(ticket_id: str, commit_sha: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/submit_review",
            json={"commit_sha": commit_sha},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()


async def complete_ticket(ticket_id: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/complete",
            json={},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()


async def reject_ticket(ticket_id: str, comment: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/reject",
            json={"comment": comment},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()


async def create_ticket(
    ticket_id: str,
    ticket_type: str,
    title: str,
    sprint_id: int | None = None,
    body: str | None = None,
    estimate: str | None = None,
) -> dict:
    payload: dict = {"id": ticket_id, "type": ticket_type, "title": title}
    if sprint_id is not None:
        payload["sprint_id"] = sprint_id
    if body is not None:
        payload["body"] = body
    if estimate is not None:
        payload["estimate"] = estimate
    async with _make_client() as client:
        r = await client.post("/tickets", json=payload, headers=_idempotency_headers())
        r.raise_for_status()
        return r.json()


async def search_tickets(query: str, top_n: int = 5) -> list[dict]:
    async with _make_client() as client:
        r = await client.post("/tickets/search", json={"query": query, "top_n": top_n})
        r.raise_for_status()
        return r.json()["results"]


async def verify_ticket(ticket_id: str) -> dict:
    """Run the ticket's acceptance criteria for real (POST /verify). Mutating:
    requires role 'reviewer' and actor != assignee; the ticket moves to
    'approved' or stays 'in_review' with criteria results persisted."""
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/verify",
            json={},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()


async def get_ticket(ticket_id: str) -> dict:
    """Return the current state of a ticket (read-only)."""
    async with _make_client() as client:
        r = await client.get(f"/tickets/{ticket_id}")
        r.raise_for_status()
        return r.json()


async def wait_for_transition(
    ticket_id: str, target_status: str, timeout_s: int = 60
) -> dict:
    """Poll until ticket reaches target_status or timeout_s seconds elapse."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        async with _make_client() as client:
            r = await client.get(f"/tickets/{ticket_id}")
            r.raise_for_status()
            ticket = r.json()
        if ticket.get("status") == target_status:
            return ticket
        await asyncio.sleep(2)
    raise TimeoutError(
        f"Ticket {ticket_id} did not reach '{target_status}' within {timeout_s}s"
    )


async def post_comment(ticket_id: str, comment: str) -> dict:
    """Post a comment on a ticket."""
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/comments",
            json={"comment": comment},
            headers=_idempotency_headers(),
        )
        r.raise_for_status()
        return r.json()
