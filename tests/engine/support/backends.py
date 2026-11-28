"""Store backends and the fixture dictionaries shared by the engine test suites.

A backend factory returns `(store, clock)`: a fresh, empty store and a Clock port whose
`advance(seconds)` moves the time the engine sees (a `FakeClock` for the in-memory store; a
shifted database clock for a database store).

The suites take the backend from a fixture named `store_backend`, defined in the conftest next
to them with `params=["memory"]`. To run the same tests on another store, add a directory with
a conftest that defines its own `store_backend` fixture and star-imports the test modules
(see tests/engine/conformance/__init__.py for the module list).
"""

from harness_core.engine.engine import Engine
from harness_core.engine.testkit import (
    CrashInjector,
    FakeApprovals,
    FakeAudit,
    FakeClock,
    InMemoryMetrics,
    InMemoryStore,
)

LEASE_TTL_S = 30
CANCEL_GRACE_S = 10


def memory_backend():
    """A fresh in-memory store with a manual clock."""
    return InMemoryStore(), FakeClock()


def conformance_env(store, clock) -> dict:
    """Fakes shared by an engine and its restarts: pass the dict as `Engine(**env)`."""
    return {
        "store": store,
        "clock": clock,
        "approvals": FakeApprovals(),
        "audit": FakeAudit(),
        "crash": CrashInjector(),
        "lease_ttl_s": LEASE_TTL_S,
        "cancel_grace_s": CANCEL_GRACE_S,
    }


def worker_env(store, clock) -> dict:
    """One engine over the backend, plus its metrics: the shape the worker tests use."""
    metrics = InMemoryMetrics()
    engine = Engine(
        store,
        clock,
        LEASE_TTL_S,
        approvals=FakeApprovals(),
        audit=FakeAudit(),
        metrics=metrics,
        cancel_grace_s=CANCEL_GRACE_S,
    )
    return {"store": store, "clock": clock, "engine": engine, "metrics": metrics}
