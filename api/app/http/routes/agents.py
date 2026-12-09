import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent, User
from app.http.middleware.auth import hash_token, require_admin_auth, require_auth
from app.usecases import agent_stats as agent_stats_svc

router = APIRouter()


class CreateAgentRequest(BaseModel):
    name: str
    role_scrum: str
    max_budget_usd: float


class CapabilitiesRequest(BaseModel):
    skills: list[str]


@router.get("/agents")
async def list_agents(
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await db.execute(select(Agent))
    return [
        {"id": a.id, "name": a.name, "role_scrum": a.role_scrum}
        for a in result.scalars().all()
    ]


@router.post("/agents", status_code=201)
async def create_agent(
    body: CreateAgentRequest,
    db: AsyncSession = Depends(get_db),
    _admin: Agent = Depends(require_admin_auth),
):
    user = User(
        email=f"agent.{body.name}@scrumboard.local",
        kind="agent",
        role=body.role_scrum,
    )
    db.add(user)
    await db.flush()

    raw_token = secrets.token_hex(32)
    agent = Agent(
        user_id=user.id,
        name=body.name,
        role_scrum=body.role_scrum,
        token_hash=hash_token(raw_token),
        max_budget_usd=body.max_budget_usd,
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)

    return {"id": agent.id, "name": agent.name, "role_scrum": agent.role_scrum, "token": raw_token}


@router.patch("/agents/{agent_id}/capabilities")
async def set_capabilities(
    agent_id: int,
    body: CapabilitiesRequest,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="agent not found")
    agent.capabilities = body.skills
    await db.commit()
    return {"agent_id": agent_id, "skills": body.skills}


@router.get("/agents/{agent_id}/capabilities")
async def get_capabilities(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return {"agent_id": agent_id, "skills": agent.capabilities or []}


@router.delete("/agents/{agent_id}", status_code=204)
async def delete_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_admin_auth),
):
    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="agent not found")
    await db.delete(agent)
    await db.commit()


@router.get("/agents/{agent_id}/stats")
async def get_agent_stats(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    _agent=Depends(require_auth),
):
    stats = await agent_stats_svc.get_stats(db, agent_id)
    if stats is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return stats
