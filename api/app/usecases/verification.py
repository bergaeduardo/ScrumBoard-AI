"""Usecase: ejecutar criteria de aceptación para un ticket y persistir resultados."""
from __future__ import annotations

import asyncio
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import criterion_executor
from app.adapters.criterion_executor import STATUS_ERROR, STATUS_FAILED
from app.domain.models import AcceptanceCriterion

DEFAULT_WORKTREES_ROOT = "/worktrees"


class WorktreeUnavailableError(Exception):
    """No hay worktree utilizable para el ticket. Mapea a HTTP 409."""


def resolve_worktree(ticket_id: str) -> str:
    """Resolver ``WORKTREES_ROOT/<ticket_id>`` y exigir que quede dentro de la raíz.

    El env var se lee en cada llamada a propósito: así los tests pueden apuntar la
    raíz a un directorio temporal sin reimportar el módulo.
    """
    root = Path(os.environ.get("WORKTREES_ROOT") or DEFAULT_WORKTREES_ROOT).resolve()
    candidate = (root / ticket_id).resolve()

    if candidate == root or not candidate.is_relative_to(root):
        raise WorktreeUnavailableError(
            f"worktree no disponible: '{ticket_id}' se resuelve fuera de WORKTREES_ROOT"
        )
    if not candidate.is_dir():
        raise WorktreeUnavailableError(f"worktree no disponible: {candidate}")

    return str(candidate)


class StaleWorktreeError(Exception):
    """El HEAD del worktree no coincide con ticket.commit_sha. Mapea a HTTP 409."""


class DirtyWorktreeError(Exception):
    """El worktree tiene cambios sin commitear. Mapea a HTTP 409."""


def _git(args: list[str], cwd: str) -> str:
    """Un worktree que no es un repo git válido (o sin el binario git) no es
    distinto, para quien llama, de un worktree no disponible: mismo 409.
    """
    try:
        result = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10
        )
    except OSError as exc:
        raise WorktreeUnavailableError(f"no se pudo ejecutar git en {cwd}: {exc}") from exc
    if result.returncode != 0:
        raise WorktreeUnavailableError(
            f"worktree no disponible: git {' '.join(args)} falló en {cwd}: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def ensure_worktree_matches_commit(worktree_path: str, expected_sha: str | None) -> None:
    """Exigir que el worktree esté en el commit revisado y sin cambios sueltos.

    Sin esto, @dev podría seguir editando después de submit_review y /verify
    aprobaría código distinto del que @qa cree estar revisando. Se comprueba
    ANTES de ejecutar ningún criterio — responde 409 sin correr nada.
    """
    head = _git(["rev-parse", "HEAD"], cwd=worktree_path)
    if expected_sha and head != expected_sha:
        raise StaleWorktreeError(
            f"HEAD del worktree ({head[:12]}) no coincide con "
            f"ticket.commit_sha ({expected_sha[:12]})"
        )
    status = _git(["status", "--porcelain"], cwd=worktree_path)
    if status:
        raise DirtyWorktreeError(
            "el worktree tiene cambios sin commitear (git status --porcelain no está vacío)"
        )


class CriteriaFailedError(ValueError):
    """Al menos un criterio se ejecutó y no pasó. Mapea a HTTP 409."""

    def __init__(self, results: list[dict]):
        self.results = results
        failed = [r["description"] for r in results if r["status"] == STATUS_FAILED]
        super().__init__(f"Criteria failed: {'; '.join(failed)}")


class NoCriteriaError(Exception):
    """El ticket no tiene ningún criterio de aceptación. Mapea a HTTP 422.

    El brief exige al menos un criterio verificable: sin eso, /verify no tiene nada
    que ejecutar y aprobar igual sería la misma falla de origen (aprobar sin ejecutar).
    """


class CriterionDefinitionError(Exception):
    """Al menos un criterio no resuelve (pytest exit 4/5). Mapea a HTTP 422."""

    def __init__(self, results: list[dict]):
        self.results = results
        broken = [
            f"{r['description']}: {r['error_reason']}"
            for r in results
            if r["status"] == STATUS_ERROR
        ]
        super().__init__(f"Criterio mal definido: {'; '.join(broken)}")


async def run_criteria(
    db: AsyncSession,
    ticket_id: str,
    commit_sha: str,
    actor_id: int,
    worktree_path: str,
) -> list[dict]:
    """Ejecutar todos los AC del ticket y persistir resultados en la sesión.

    No lanza excepciones por criterios fallidos ni mal definidos: devuelve los
    resultados para que el llamador confirme la transacción antes de decidir. Así
    `passed` y `output_digest` no se pierden en el rollback cuando algo falla.

    Un criterio con ``status == "error"`` deja ``passed`` en NULL: nunca llegó a
    evaluarse, y NULL ya significa "no verificado" para el cierre de sprint.
    """
    result = await db.execute(
        select(AcceptanceCriterion).where(AcceptanceCriterion.ticket_id == ticket_id)
    )
    criteria = list(result.scalars().all())

    if not criteria:
        raise NoCriteriaError(f"el ticket {ticket_id} no tiene ningún criterio de aceptación")

    results: list[dict] = []

    for c in criteria:
        loop = asyncio.get_event_loop()
        cr = await loop.run_in_executor(
            None,
            lambda _c=c: criterion_executor.execute(
                runner=_c.runner,
                target=_c.target,
                cwd=worktree_path,
            ),
        )

        c.passed = None if cr.status == STATUS_ERROR else cr.passed
        c.output_digest = cr.output_digest
        c.verified_by = actor_id
        c.last_run_at = datetime.now(timezone.utc)
        c.commit_sha_verified = commit_sha

        results.append(
            {
                "id": c.id,
                "description": c.description,
                "target": c.target,
                "status": cr.status,
                "passed": c.passed,
                "output_digest": cr.output_digest,
                "error_reason": cr.error_reason,
                "commit_sha_verified": commit_sha,
            }
        )

    return results


def raise_for_results(results: list[dict]) -> None:
    """Lanzar la excepción que corresponda. Llamar DESPUÉS de confirmar la transacción.

    Un criterio mal definido tiene prioridad sobre uno fallido: si el target no
    resuelve, el "fallo" de los demás no es información confiable todavía.
    """
    if any(r["status"] == STATUS_ERROR for r in results):
        raise CriterionDefinitionError(results)
    if any(r["status"] == STATUS_FAILED for r in results):
        raise CriteriaFailedError(results)
