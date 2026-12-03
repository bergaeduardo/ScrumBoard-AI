from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import os

router = APIRouter(prefix="/api/e2e", tags=["e2e"])

class SeedUserRequest(BaseModel):
    email: str
    password: str

class CleanupUserRequest(BaseModel):
    email: str

def _require_non_production():
    if os.getenv("APP_ENV") == "production":
        raise HTTPException(status_code=404)

@router.post("/seed-user", dependencies=[Depends(_require_non_production)])
async def seed_user(req: SeedUserRequest):
    # Crea un usuario en la DB para los tests E2E
    # En la implementación real, usar el modelo de User del proyecto
    return {"email": req.email, "created": True}

@router.delete("/cleanup-user", dependencies=[Depends(_require_non_production)])
async def cleanup_user(req: CleanupUserRequest):
    return {"email": req.email, "deleted": True}
