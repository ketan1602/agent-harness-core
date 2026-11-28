"""Bearer JWT authentication as a pluggable FastAPI dependency.

Signing keys come from an injectable KeyResolver (production: the JWKS at HARNESS_ENGINE_JWKS_URL;
tests: a local key). A token is never logged: a rejection logs the failure class only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import jwt
from fastapi import HTTPException, Request

from harness_core.logger import get_logger

from .auth_config import JWKS_URL_ENV, AuthConfig

log = get_logger(__name__)
# Asymmetric only: never HS* (key confusion) and never "none".
ALGORITHMS = ["RS256", "RS384", "RS512", "ES256", "ES384"]
_REQUIRED_CLAIMS = ["exp", "iss", "aud", "sub"]
_JWKS_TIMEOUT_S = 5


class KeyResolver(Protocol):
    def signing_key(self, token: str) -> Any:
        """Return the public key that verifies `token`, or raise."""


@dataclass(frozen=True)
class Principal:
    subject: str


class JwksResolver:
    """Production resolver: fetches the key set from `jwks_url` and caches it (PyJWKClient)."""

    def __init__(self, jwks_url: str) -> None:
        self._client = jwt.PyJWKClient(jwks_url, timeout=_JWKS_TIMEOUT_S)

    def signing_key(self, token: str) -> Any:
        return self._client.get_signing_key_from_jwt(token).key


def _reject(reason: str) -> HTTPException:
    log.warning("auth_rejected", reason=reason)
    return HTTPException(
        status_code=401,
        detail="invalid or missing bearer token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _anonymous(request: Request) -> Principal:
    request.state.principal = Principal("anonymous-test")
    return request.state.principal


def _resolver(config: AuthConfig, resolver: KeyResolver | None) -> KeyResolver:
    if resolver is not None:
        return resolver
    if not config.jwks_url:
        raise RuntimeError(f"{JWKS_URL_ENV} must be set (see .env.example)")
    return JwksResolver(config.jwks_url)


def make_authenticator(
    config: AuthConfig, resolver: KeyResolver | None = None
) -> Callable[[Request], Principal]:
    """The dependency. Sets request.state.principal; 401 for a missing, malformed, expired,
    wrong-issuer or wrong-audience token. Raises at construction if settings are incomplete."""
    if config.disabled:
        log.warning("auth_disabled", detail="every request is treated as authenticated")
        return _anonymous
    keys = _resolver(config, resolver)

    def authenticate(request: Request) -> Principal:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _reject("no_bearer")
        try:
            claims = jwt.decode(
                token,
                keys.signing_key(token),
                algorithms=ALGORITHMS,
                audience=config.audience,
                issuer=config.issuer,
                options={"require": _REQUIRED_CLAIMS},
            )
        except Exception as exc:  # any failure is a 401; the class is logged, never the token
            raise _reject(type(exc).__name__) from exc
        request.state.principal = Principal(str(claims["sub"]))
        return request.state.principal

    return authenticate
