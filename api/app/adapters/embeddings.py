import os

import httpx

_EMBED_URL = os.environ.get("EMBED_URL", "http://localhost:11434/api/embeddings")
_EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")


async def get_embedding(text: str) -> list[float]:
    """Call embedding service. Raise httpx.HTTPStatusError on failure."""
    async with httpx.AsyncClient() as client:
        r = await client.post(_EMBED_URL, json={"model": _EMBED_MODEL, "prompt": text})
        r.raise_for_status()
        return r.json()["embedding"]
