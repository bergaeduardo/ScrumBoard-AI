import logging
import os

import httpx

logger = logging.getLogger(__name__)

_GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
_GITHUB_REPO = os.environ.get("GITHUB_REPO", "")
_API_BASE = "https://api.github.com"


async def post_commit_status(sha: str, state: str, description: str) -> None:
    if not _GITHUB_TOKEN or not _GITHUB_REPO or not sha:
        return
    url = f"{_API_BASE}/repos/{_GITHUB_REPO}/statuses/{sha}"
    headers = {
        "Authorization": f"Bearer {_GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {"state": state, "description": description, "context": "scrumboard-ai"}
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, headers=headers, timeout=5.0)
            resp.raise_for_status()
        logger.info("GitHub commit status %s posted for %s on %s", state, sha[:8], _GITHUB_REPO)
    except Exception as exc:
        logger.warning("GitHub commit status post failed (non-blocking): %s", exc)
