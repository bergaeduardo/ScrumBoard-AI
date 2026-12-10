"""Usecase: ejecutar criteria de aceptación para un ticket y persistir resultados."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import criterion_executor
from app.domain.models import AcceptanceCriterion


async def run_criteria(
    db: AsyncSession,
    ticket_id: str,
    commit_sha: str,
    actor_id: int,
    worktree_path: str,
) -> list[dict]:
    """Ejecutar todos los AC del ticket y persistir resultados.

    Retorna lista de dicts con {id, description, passed, output_digest, commit_sha_verified}.
    Levanta ValueError si algún criterio falla, con detalle del criterio.
    """
    result = await db.execute(
        select(AcceptanceCriterion).where(AcceptanceCriterion.ticket_id == ticket_id)
    )
    criteria = list(result.scalars().all())

    failures = []
    results = []

    for c in criteria:
        # Ejecutar en un executor para no bloquear el event loop
        loop = asyncio.get_event_loop()
        cr = await loop.run_in_executor(
            None,
            lambda _c=c: criterion_executor.execute(
                runner=_c.runner,
                target=_c.target,
                cwd=worktree_path,
            ),
        )

        # Persistir resultado
        c.passed = cr.passed
        c.output_digest = cr.output_digest
        c.verified_by = actor_id
        c.last_run_at = datetime.now(timezone.utc)
        c.commit_sha_verified = commit_sha

        results.append(
            {
                "id": c.id,
                "description": c.description,
                "passed": cr.passed,
                "output_digest": cr.output_digest,
                "commit_sha_verified": commit_sha,
            }
        )

        if not cr.passed:
            failures.append(c.description)

    if failures:
        raise ValueError(f"Criteria failed: {'; '.join(failures)}")

    return results
