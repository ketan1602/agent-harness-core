"""GET /metrics: Prometheus exposition of the engine's Metrics port."""

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

router = APIRouter()


@router.get("/metrics")
def metrics(request: Request) -> Response:
    body = generate_latest(request.app.state.prom.registry)
    return Response(body, media_type=CONTENT_TYPE_LATEST)
