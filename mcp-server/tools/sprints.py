import os
import httpx


def _make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {os.environ.get('AGENT_TOKEN', '')}"},
    )


async def get_sprint_summary(sprint_id: int) -> dict:
    async with _make_client() as client:
        r = await client.get(f"/sprints/{sprint_id}/summary")
        r.raise_for_status()
        return r.json()


async def generate_sprint_report(sprint_id: int) -> dict:
    async with _make_client() as client:
        r = await client.post(f"/sprints/{sprint_id}/report")
        r.raise_for_status()
        return r.json()
