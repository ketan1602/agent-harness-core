"""Health: /health is liveness (always 200) and reports readiness; /health/ready is 503 when degraded."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from harness_core.logger import get_logger

router = APIRouter()
log = get_logger(__name__)


def _ready(request: Request) -> bool:
    try:
        request.app.state.readiness()
    except Exception as exc:  # noqa: BLE001 - any probe failure means not ready
        log.warning("readiness_failed", error_type=type(exc).__name__)
        return False
    return True


@router.get("/health")
def health(request: Request):
    return {"live": True, "ready": _ready(request)}


@router.get("/health/ready")
def ready(request: Request):
    ok = _ready(request)
    return JSONResponse({"ready": ok}, status_code=200 if ok else 503)
