"""Idempotency-Key: validación del header y caché de respuestas en Postgres.

La caché vive en Postgres e indexada por (clave, actor, método+ruta). En memoria
se perdía al reiniciar, no se compartía entre workers y estaba indexada solo por
la clave: otro agente que repitiera la clave recibía la respuesta ajena.

Uso en una ruta:

    @router.post("/tickets/{ticket_id}/claim")
    async def claim(ticket_id: str, idem: IdempotencyScope = Depends(idempotency_scope)):
        cached = await idem.get()
        if cached is not None:
            status_code, body = cached
            return JSONResponse(content=body, status_code=status_code)
        result = await do_work(..., idempotency_key=idem.key)
        await idem.put(200, result)
        return JSONResponse(content=result, status_code=200)
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import IdempotencyCache
from app.http.middleware.auth import require_auth


async def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    """FastAPI dependency — lee ``Idempotency-Key``; sin header, HTTP 400."""
    if not idempotency_key:
        raise HTTPException(
            status_code=400,
            detail="Idempotency-Key header is required for mutation endpoints",
        )
    return idempotency_key


def actor_identity(agent) -> str:
    """Identidad estable del llamador: id de agente, o `sub` del JWT humano."""
    agent_id = getattr(agent, "id", None)
    if isinstance(agent_id, int):
        return f"agent:{agent_id}"
    sub = getattr(agent, "sub", None) or agent_id
    return f"human:{sub}"


@dataclass
class IdempotencyScope:
    """Una entrada de caché acotada a (clave, actor, método+ruta)."""

    key: str
    actor: str
    endpoint: str
    db: AsyncSession

    async def get(self) -> tuple[int, dict] | None:
        result = await self.db.execute(
            select(IdempotencyCache.status_code, IdempotencyCache.response_body).where(
                IdempotencyCache.key == self.key,
                IdempotencyCache.actor == self.actor,
                IdempotencyCache.endpoint == self.endpoint,
            )
        )
        row = result.first()
        return (row[0], row[1]) if row is not None else None

    async def put(self, status_code: int, body: dict) -> None:
        # ON CONFLICT DO NOTHING: dos requests concurrentes con la misma clave no
        # deben romper; la primera en llegar define la respuesta guardada.
        await self.db.execute(
            pg_insert(IdempotencyCache)
            .values(
                key=self.key,
                actor=self.actor,
                endpoint=self.endpoint,
                status_code=status_code,
                response_body=body,
            )
            .on_conflict_do_nothing(constraint="uq_idempotency_scope")
        )
        await self.db.commit()


async def idempotency_scope(
    request: Request,
    db: AsyncSession = Depends(get_db),
    agent=Depends(require_auth),
    key: str = Depends(require_idempotency_key),
) -> IdempotencyScope:
    """Dependency que arma el scope de idempotencia de la request en curso."""
    return IdempotencyScope(
        key=key,
        actor=actor_identity(agent),
        endpoint=f"{request.method} {request.url.path}",
        db=db,
    )


# ── Caché en memoria (solo soporte de tests) ──────────────────────────────────
# Las rutas reales usan IdempotencyScope sobre Postgres. Esto queda para la
# mini-app de tests/test_idempotency.py, que es un AC declarado de SCRUM-077.

_cache: dict[str, tuple[int, dict]] = {}


def get_cached(key: str) -> tuple[int, dict] | None:
    return _cache.get(key)


def put_cache(key: str, status_code: int, body: dict) -> None:
    _cache[key] = (status_code, body)


def _clear_cache_for_tests() -> None:
    _cache.clear()
