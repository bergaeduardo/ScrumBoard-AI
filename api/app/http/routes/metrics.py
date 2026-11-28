from fastapi import APIRouter
from fastapi.responses import Response
from prometheus_client import Counter, generate_latest

router = APIRouter()

# Prometheus text exposition format 0.0.4
_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

ticket_transitions_total = Counter(
    "ticket_transitions_total",
    "Total ticket state transitions",
)


@router.get("/metrics")
async def metrics():
    return Response(
        content=generate_latest(),
        media_type=_CONTENT_TYPE,
    )
