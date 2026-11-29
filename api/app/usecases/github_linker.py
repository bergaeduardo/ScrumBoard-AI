import logging
import os
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import Ticket
from app.domain.state_machine import DomainError
from app.usecases import tickets as ticket_svc

logger = logging.getLogger(__name__)

_TICKET_RE = re.compile(r"\b(SCRUM-\d+)\b", re.IGNORECASE)
GITHUB_ACTOR_ID = int(os.environ.get("GITHUB_ACTOR_ID", "0"))


def _extract_ticket_ids(text: str) -> list[str]:
    return [m.upper() for m in _TICKET_RE.findall(text or "")]


async def _get_ticket(db: AsyncSession, ticket_id: str) -> Ticket | None:
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    return result.scalar_one_or_none()


async def handle_pull_request(db: AsyncSession, payload: dict) -> None:
    action = payload.get("action")
    pr = payload.get("pull_request", {})
    body = pr.get("body") or ""
    title = pr.get("title") or ""
    head_sha = pr.get("head", {}).get("sha", "")
    merged = pr.get("merged", False)

    ticket_ids = _extract_ticket_ids(f"{title} {body}")
    if not ticket_ids:
        return

    for ticket_id in ticket_ids:
        ticket = await _get_ticket(db, ticket_id)
        if ticket is None:
            logger.warning("GitHub linker: ticket %s not found, skipping", ticket_id)
            continue

        if action == "opened":
            try:
                await ticket_svc.submit_review(db, ticket_id, head_sha, GITHUB_ACTOR_ID)
                logger.info("GitHub linker: submit_review on %s (SHA %s)", ticket_id, head_sha)
            except DomainError as exc:
                logger.warning("GitHub linker: submit_review failed for %s: %s", ticket_id, exc)

        elif action == "closed" and merged:
            try:
                await ticket_svc.complete(db, ticket_id, GITHUB_ACTOR_ID)
                logger.info("GitHub linker: complete on %s", ticket_id)
            except DomainError as exc:
                logger.warning("GitHub linker: complete failed for %s: %s", ticket_id, exc)

        elif action == "closed" and not merged:
            logger.info("GitHub linker: PR closed without merge for %s — no-op", ticket_id)


async def handle_push(db: AsyncSession, payload: dict) -> None:
    commits = payload.get("commits", [])
    if not commits:
        return

    last_commit = commits[-1]
    last_sha = last_commit.get("id", "")

    for commit in commits:
        message = commit.get("message", "")
        sha = commit.get("id", last_sha)
        ticket_ids = _extract_ticket_ids(message)

        for ticket_id in ticket_ids:
            result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
            ticket = result.scalar_one_or_none()
            if ticket is None:
                logger.info("GitHub linker: push references unknown ticket %s — skip", ticket_id)
                continue
            # Use last commit SHA for the last commit, actual SHA otherwise
            effective_sha = last_sha if commit is commits[-1] else sha
            ticket.commit_sha = effective_sha
            await db.flush()
            logger.info("GitHub linker: set commit_sha=%s on %s", effective_sha, ticket_id)

    await db.commit()
