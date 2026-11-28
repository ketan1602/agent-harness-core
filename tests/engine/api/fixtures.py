"""Fixtures shared by the API tests (and by the Postgres directory, which re-runs them)."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from harness_core.engine.api import AuthConfig, PromMetrics, create_app, make_authenticator
from harness_core.engine.engine import Engine
from harness_core.engine.triggers import build_trigger

BODY = {"owner": "o1", "actor": "a1", "workflow_hash": "act"}
TRIGGER = {
    "kind": "event",
    "name": "alert",
    "owner": "o1",
    "actor": "a1",
    "workflow_hash": "act",
}


@pytest.fixture
def api(store_backend):
    """(client, (engine, prom), readiness state) with auth explicitly disabled."""
    store, clock = store_backend
    prom = PromMetrics()
    engine = Engine(store, clock, 30, metrics=prom)
    state = {"ok": True}

    def readiness():
        if not state["ok"]:
            raise RuntimeError("db down")

    app = create_app(
        engine,
        prom,
        readiness,
        {"alert": build_trigger(TRIGGER)},
        authenticator=make_authenticator(AuthConfig(disabled=True)),
    )
    return TestClient(app), (engine, prom), state
