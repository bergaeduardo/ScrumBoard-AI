import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.logging import RequestLoggingMiddleware
from app.http.middleware.rate_limit import RateLimitMiddleware
from app.http.routes.agents import router as agents_router
from app.http.routes.audit import router as audit_router
from app.http.routes.boards import router as boards_router
from app.http.routes.github import router as github_router
from app.http.routes.health import router as health_router
from app.http.routes.metrics import router as metrics_router
from app.http.routes.sprint_planner import router as sprint_planner_router
from app.http.routes.sprints import router as sprints_router
from app.http.routes.stream import router as stream_router
from app.http.routes.subscriptions import router as subscriptions_router
from app.http.routes.import_export import router as import_export_router
from app.http.routes.tickets import router as tickets_router
from app.http.routes.webhooks import router as webhooks_router


_INSECURE_SECRET_KEYS = {"", "dev_secret", "CHANGE_ME_at_least_32_random_chars"}
_INSECURE_DB_PASSWORDS = {"", "scrumboard_pass", "postgres", "CHANGE_ME_strong_password_here"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.environ.get("APP_ENV") == "production":
        if os.environ.get("SKIP_AUTH", "").lower() == "true":
            raise RuntimeError("SKIP_AUTH=true no está permitido en producción")
        for var in ["JWKS_URL", "BETTER_AUTH_ISSUER", "BETTER_AUTH_AUDIENCE"]:
            if not os.environ.get(var):
                raise RuntimeError(f"Variable de entorno requerida en producción: {var}")
        if os.environ.get("SECRET_KEY", "") in _INSECURE_SECRET_KEYS:
            raise RuntimeError("SECRET_KEY no puede estar vacío ni usar el valor por defecto en producción")
        if os.environ.get("POSTGRES_PASSWORD", "") in _INSECURE_DB_PASSWORDS:
            raise RuntimeError("POSTGRES_PASSWORD no puede estar vacío ni usar el valor por defecto en producción")
    yield

app = FastAPI(title="ScrumBoard-AI API", version="0.1.0", lifespan=lifespan)

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware)
# CORSMiddleware is added last so Starlette places it outermost (runs first),
# which is required for preflight OPTIONS to return CORS headers before any
# rate-limiting or auth layer can short-circuit the response.
_cors_origins = os.environ.get("CORS_ALLOW_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_TRANSITION_RE = re.compile(r"^/tickets/[^/]+/transition$")


@app.middleware("http")
async def _count_transitions(request: Request, call_next):
    response = await call_next(request)
    if request.method == "POST" and _TRANSITION_RE.match(request.url.path):
        from app.http.routes.metrics import ticket_transitions_total
        ticket_transitions_total.inc()
    return response


app.include_router(health_router)
app.include_router(agents_router)
app.include_router(audit_router)
app.include_router(boards_router)
app.include_router(github_router)
app.include_router(metrics_router)
app.include_router(sprint_planner_router)
app.include_router(sprints_router)
app.include_router(stream_router)
app.include_router(subscriptions_router)
app.include_router(import_export_router)
app.include_router(tickets_router)
app.include_router(webhooks_router)
