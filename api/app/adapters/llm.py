import os

import httpx

_API_URL = "https://api.anthropic.com/v1/messages"
_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
_MODEL = os.environ.get("LLM_MODEL", "claude-haiku-5-5")


async def generate(prompt: str, max_tokens: int = 512) -> str:
    """Call the Claude API and return the text response."""
    headers = {
        "x-api-key": _API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": _MODEL,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    async with httpx.AsyncClient() as client:
        r = await client.post(_API_URL, json=payload, headers=headers, timeout=30.0)
        r.raise_for_status()
        return r.json()["content"][0]["text"]
