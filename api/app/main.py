from fastapi import FastAPI

from app.http.routes.agents import router as agents_router
from app.http.routes.boards import router as boards_router
from app.http.routes.sprints import router as sprints_router
from app.http.routes.stream import router as stream_router
from app.http.routes.tickets import router as tickets_router

app = FastAPI(title="ScrumBoard-AI API", version="0.1.0")

app.include_router(agents_router)
app.include_router(boards_router)
app.include_router(sprints_router)
app.include_router(stream_router)
app.include_router(tickets_router)


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
