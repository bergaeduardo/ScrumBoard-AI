import os
import httpx


def _make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
    )


async def list_tickets(board_id: int, status: str | None = None) -> list[dict]:
    params: dict = {}
    if status is not None:
        params["status"] = status
    async with _make_client() as client:
        r = await client.get(f"/boards/{board_id}/tickets", params=params)
        r.raise_for_status()
        return r.json()


async def _get_ticket(ticket_id: str) -> dict:
    async with _make_client() as client:
        r = await client.get(f"/tickets/{ticket_id}")
        r.raise_for_status()
        return r.json()


async def claim_ticket(ticket_id: str, actor_id: int) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/claim",
            json={"actor_id": actor_id},
        )
        r.raise_for_status()
        return r.json()


async def submit_review_ticket(ticket_id: str, actor_id: int, commit_sha: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"actor_id": actor_id, "action": "submit_review", "commit_sha": commit_sha},
        )
        r.raise_for_status()
        return r.json()


async def complete_ticket(ticket_id: str, actor_id: int) -> dict:
    ticket = await _get_ticket(ticket_id)
    if ticket.get("assignee_id") == actor_id:
        raise PermissionError(
            f"403: Review gate: actor {actor_id} is the assignee and cannot self-approve"
        )
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"actor_id": actor_id, "action": "complete"},
        )
        r.raise_for_status()
        return r.json()


async def reject_ticket(ticket_id: str, actor_id: int, comment: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"actor_id": actor_id, "action": "reject", "comment": comment},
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
        r = await client.post("/tickets", json=payload)
        r.raise_for_status()
        return r.json()


async def search_tickets(query: str, top_n: int = 5) -> list[dict]:
    async with _make_client() as client:
        r = await client.post("/tickets/search", json={"query": query, "top_n": top_n})
        r.raise_for_status()
        return r.json()["results"]


async def update_ticket_status(ticket_id: str, status: str, idempotency_key: str | None = None) -> dict:
    headers: dict = {}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/transition",
            json={"status": status},
            headers=headers,
        )
        r.raise_for_status()
        return r.json()
