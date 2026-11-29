import os
import httpx


def _make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
    )


async def get_agent_stats(agent_id: int) -> dict:
    async with _make_client() as client:
        r = await client.get(f"/agents/{agent_id}/stats")
        r.raise_for_status()
        return r.json()
