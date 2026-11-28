"""`python -m harness_core.engine.worker`: env-configured worker process.

Required: HARNESS_ENGINE_DATABASE_URL, HARNESS_ENGINE_LEASE_TTL_S and
HARNESS_ENGINE_ACTIVITIES ("package.module:registry" names the ActivityRegistry to serve).
Optional: HARNESS_ENGINE_OWNER_LIMIT, HARNESS_ENGINE_WORKER_ID. A missing or malformed
required value stops startup with an error that names the variable (never its value).
"""

import importlib
import os
import socket

import structlog

from harness_core.engine.wiring import LEASE_TTL_ENV, build_engine, env_number, require_env

from . import Worker
from .registry import ActivityRegistry

ACTIVITIES_ENV = "HARNESS_ENGINE_ACTIVITIES"
WORKER_ID_ENV = "HARNESS_ENGINE_WORKER_ID"


def load_registry(spec: str) -> ActivityRegistry:
    """Resolve "package.module:attr" to an ActivityRegistry or fail naming the variable."""
    module, _, attr = spec.partition(":")
    if not module or not attr:
        raise RuntimeError(f"{ACTIVITIES_ENV} must look like package.module:registry")
    try:
        registry = getattr(importlib.import_module(module), attr)
    except (ImportError, AttributeError) as exc:
        raise RuntimeError(f"{ACTIVITIES_ENV} does not resolve ({type(exc).__name__})") from exc
    if not isinstance(registry, ActivityRegistry):
        raise TypeError(f"{ACTIVITIES_ENV} must name an ActivityRegistry")
    return registry


def main() -> None:
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ]
    )
    registry = load_registry(require_env(ACTIVITIES_ENV))
    lease_ttl_s = env_number(LEASE_TTL_ENV, float)
    engine, _ = build_engine()
    worker_id = os.environ.get(WORKER_ID_ENV) or f"{socket.gethostname()}-{os.getpid()}"
    Worker(engine, registry, worker_id, lease_ttl_s).run_forever(install_signals=True)


if __name__ == "__main__":
    main()
