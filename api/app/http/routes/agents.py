import secrets
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db import get_db
from app.domain.models import Agent, User
from app.http.middleware.auth import hash_token

router = APIRouter()


class CreateAgentRequest(BaseModel):
    name: str
    role_scrum: str
    max_budget_usd: float


@router.post("/agents", status_code=201)
async def create_agent(body: CreateAgentRequest, db: AsyncSession = Depends(get_db)):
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
