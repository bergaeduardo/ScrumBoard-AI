from fastapi import Depends, FastAPI

from app.http.middleware.auth import require_auth
from app.http.routes.agents import router as agents_router

app = FastAPI(title="ScrumBoard-AI API", version="0.1.0")

app.include_router(agents_router)


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/boards")
async def list_boards(agent=Depends(require_auth)):
    return []
