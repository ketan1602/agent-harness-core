"""Authentication settings. Issuer, audience and JWKS location come only from the environment
or constructor arguments; there are no defaults, and a missing value is a loud startup error."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

ISSUER_ENV = "HARNESS_ENGINE_JWT_ISSUER"
AUDIENCE_ENV = "HARNESS_ENGINE_JWT_AUDIENCE"
JWKS_URL_ENV = "HARNESS_ENGINE_JWKS_URL"
_REQUIRED = (("issuer", ISSUER_ENV), ("audience", AUDIENCE_ENV), ("jwks_url", JWKS_URL_ENV))


@dataclass(frozen=True)
class AuthConfig:
    """`disabled=True` is the only way to run without settings: it is explicit and logged loudly.

    `jwks_url` may be empty only when the authenticator is given its own key resolver.
    """

    issuer: str = ""
    audience: str = ""
    jwks_url: str = ""
    disabled: bool = False

    def __post_init__(self) -> None:
        if self.disabled:
            return
        missing = [env for attr, env in _REQUIRED[:2] if not getattr(self, attr)]
        if missing:
            raise RuntimeError(f"{', '.join(missing)} must be set (see .env.example)")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AuthConfig:
        """Read all three settings; names every missing variable, never a value."""
        source = os.environ if env is None else env
        missing = [name for _, name in _REQUIRED if not source.get(name)]
        if missing:
            raise RuntimeError(f"{', '.join(missing)} must be set (see .env.example)")
        return cls(**{attr: source[name] for attr, name in _REQUIRED})
