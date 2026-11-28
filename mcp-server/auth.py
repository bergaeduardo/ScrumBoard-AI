import os
import httpx


def get_token() -> str:
    token = os.environ.get("AGENT_TOKEN", "")
    if not token:
        raise ValueError("AGENT_TOKEN is not set")
    return token


def make_client() -> httpx.AsyncClient:
    token = get_token()
    return httpx.AsyncClient(
        base_url=os.environ.get("API_BASE_URL", "http://localhost:8000"),
        headers={"Authorization": f"Bearer {token}"},
    )
