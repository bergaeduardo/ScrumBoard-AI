import os
import uuid

import httpx


def _make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
    )


def _idempotency_headers() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def auto_assign_ticket(ticket_id: str) -> dict:
    async with _make_client() as client:
        r = await client.post(
            f"/tickets/{ticket_id}/auto-assign",
            headers=_idempotency_headers(),
        )
        if r.status_code == 401 or r.status_code == 403:
            return {"error": "Unauthorized", "code": "AUTH_ERROR"}
        r.raise_for_status()
        return r.json()


async def get_conflict_report(board_id: int) -> list[dict]:
    async with _make_client() as client:
        r = await client.get(f"/boards/{board_id}/conflicts")
        if r.status_code == 401 or r.status_code == 403:
            return [{"error": "Unauthorized", "code": "AUTH_ERROR"}]
        r.raise_for_status()
        return r.json()


async def subscribe_to_board(board_id: int) -> dict:
    """Returns the SSE subscription endpoint for the agent to connect to."""
    base_url = os.environ.get("API_BASE_URL", "http://localhost:8000")
    return {
        "board_id": board_id,
        "sse_url": f"{base_url}/boards/{board_id}/subscribe",
        "instructions": "Connect to sse_url with your Bearer token to receive real-time board events.",
    }
