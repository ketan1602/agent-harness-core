"""FastAPI app factory. Engine, readiness probe and triggers are injected (tests, main)."""

from collections.abc import Callable

from fastapi import Depends, FastAPI

from harness_core.engine.ports import Engine

from .prom import PromMetrics
from .routes import health, metrics, runs, triggers


def create_app(
    engine: Engine,
    prom: PromMetrics,
    readiness: Callable[[], None],
    trigger_map: dict | None = None,
    *,
    authenticator: Callable,
) -> FastAPI:
    """`authenticator` guards /api/v1 (see auth.make_authenticator). It is required, so an app
    can not be built open by accident. /health and /metrics stay open for probes and scraping."""
    app = FastAPI(title="harness-engine")
    app.state.engine, app.state.prom = engine, prom
    app.state.readiness, app.state.triggers = readiness, trigger_map or {}
    for module in (health, metrics):
        app.include_router(module.router)
    for module in (runs, triggers):
        app.include_router(module.router, dependencies=[Depends(authenticator)])
    return app
