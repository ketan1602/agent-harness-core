"""Shared plumbing for grant-based token sources: endpoint, client auth, cache, one fetch path.
Subclasses decide the grant parameters and the cache key; callers only see `() -> str`."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

from harness_core.kernel.auth.cache import TokenCache
from harness_core.kernel.auth.clientauth import ClientAuth
from harness_core.kernel.auth.endpoint import require_secure_url
from harness_core.kernel.auth.errors import TokenError
from harness_core.kernel.auth.grant import Grant, request_grant
from harness_core.logger import get_logger

log = get_logger(__name__)
DEFAULT_SKEW, DEFAULT_TIMEOUT = 30.0, 10.0


class GrantTokenSource:
    grant_type = ""

    def __init__(
        self,
        token_url: str,
        client_id: str,
        client_secret: str,
        *,
        audience: str | None = None,
        scope: str | None = None,
        auth_method: str = "client_secret_basic",
        http: httpx.Client | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        skew: float = DEFAULT_SKEW,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = require_secure_url(token_url, "token_url")
        self._auth = ClientAuth(client_id, client_secret, auth_method)
        self._audience, self._scope = audience or None, scope or None
        self._http = http or httpx.Client(timeout=timeout, follow_redirects=False)
        self._cache = TokenCache(skew, clock)

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(client_id={self._auth.client_id!r}, "
            f"audience={self._audience!r})"
        )

    __str__ = __repr__

    def _acquire(self, key: str, params: dict[str, str]) -> str:
        return self._cache.get(key, lambda: self._fetch(params))

    def _fetch(self, params: dict[str, str]) -> Grant:
        form, headers = {"grant_type": self.grant_type, **params}, {}
        for name, value in (("audience", self._audience), ("scope", self._scope)):
            if value:
                form[name] = value
        self._auth.apply(form, headers)
        try:
            grant = request_grant(self._http, self._url, form, headers)
        except TokenError as exc:
            log.warning(
                "token_request_failed",
                grant=self.grant_type,
                kind=exc.kind,
                status=exc.status,
                client_id=self._auth.client_id,
            )
            raise
        log.info(
            "token_acquired",
            grant=self.grant_type,
            client_id=self._auth.client_id,
            audience=self._audience,
            expires_in=grant.lifetime,
        )
        return grant
