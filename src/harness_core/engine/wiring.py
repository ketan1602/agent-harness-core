"""Build an Engine from the environment (Postgres only). Missing config is a loud error.

Variables: HARNESS_ENGINE_DATABASE_URL (read by the store), HARNESS_ENGINE_LEASE_TTL_S
(required), HARNESS_ENGINE_OWNER_LIMIT (optional). None of them has a default value.
"""

import os

from harness_core.engine.engine import Engine
from harness_core.engine.ports import Metrics

LEASE_TTL_ENV = "HARNESS_ENGINE_LEASE_TTL_S"
OWNER_LIMIT_ENV = "HARNESS_ENGINE_OWNER_LIMIT"


def require_env(name: str) -> str:
    """The value of a required variable; a missing or empty one stops startup (name only)."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} must be set")
    return value


def env_number(name: str, kind: type, required: bool = True):
    """Parse a numeric variable; a malformed value names the variable, never its content."""
    raw = require_env(name) if required else os.environ.get(name)
    if not raw:
        return None
    try:
        return kind(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be a valid {kind.__name__}") from None


def build_engine(metrics: Metrics | None = None):
    """Returns (engine, store). DSN, lease TTL and the optional limit come from env vars."""
    from harness_core.engine.stores.postgres import DbClock, PostgresStore

    store = PostgresStore()  # reads HARNESS_ENGINE_DATABASE_URL, raises if absent
    engine = Engine(
        store,
        DbClock(store),
        env_number(LEASE_TTL_ENV, float),
        metrics=metrics,
        owner_limit=env_number(OWNER_LIMIT_ENV, int, required=False),
    )
    return engine, store
