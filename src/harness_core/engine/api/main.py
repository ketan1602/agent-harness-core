"""Run: uvicorn --factory harness_core.engine.api.main:create_app_from_env

Settings come from the environment: HARNESS_ENGINE_DATABASE_URL, HARNESS_ENGINE_LEASE_TTL_S,
HARNESS_ENGINE_JWT_ISSUER, HARNESS_ENGINE_JWT_AUDIENCE, HARNESS_ENGINE_JWKS_URL (optional:
HARNESS_ENGINE_OWNER_LIMIT). Anything missing stops startup before the app exists.
"""

from harness_core.engine.wiring import build_engine

from .app import create_app
from .auth import make_authenticator
from .auth_config import AuthConfig
from .prom import PromMetrics


def create_app_from_env(*, auth_disabled: bool = False):
    """Build the app from the environment.

    `auth_disabled=True` is the only way to start without JWT settings; it logs a loud warning.
    There is deliberately no environment switch for it.
    """
    config = AuthConfig(disabled=True) if auth_disabled else AuthConfig.from_env()
    authenticator = make_authenticator(config)  # raises here if auth is not configured
    prom = PromMetrics()
    engine, store = build_engine(prom)
    return create_app(engine, prom, store.ping, authenticator=authenticator)
