"""OpenID Connect discovery: `{issuer}/.well-known/openid-configuration`, cached per issuer.
The issuer is required and must equal the document's `issuer` exactly; a mismatch is loud."""

from __future__ import annotations

import threading

import httpx

from harness_core.kernel.auth import errors
from harness_core.kernel.auth.endpoint import require_secure_url
from harness_core.kernel.auth.errors import TokenError
from harness_core.kernel.provider.errors import ConfigError
from harness_core.logger import get_logger

log = get_logger(__name__)
WELL_KNOWN = "/.well-known/openid-configuration"
_CACHE: dict[str, dict] = {}
_LOCK = threading.Lock()


def clear_discovery_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _download(issuer: str, http: httpx.Client | None, timeout: float) -> dict:
    url = issuer.rstrip("/") + WELL_KNOWN
    try:
        response = (http or httpx.Client(timeout=timeout)).get(url)
    except httpx.TimeoutException:
        raise TokenError(errors.TIMEOUT) from None
    except httpx.HTTPError:
        raise TokenError(errors.UNREACHABLE) from None
    if response.status_code != 200:
        raise TokenError(errors.DISCOVERY, response.status_code)
    try:
        doc = response.json()
    except ValueError:
        raise TokenError(errors.INVALID_RESPONSE, 200) from None
    if not isinstance(doc, dict):
        raise TokenError(errors.INVALID_RESPONSE, 200)
    return doc


def oidc_discovery(
    issuer_url: str, *, http: httpx.Client | None = None, timeout: float = 10.0
) -> dict:
    """The provider metadata for `issuer_url` (a copy; the cache is never exposed)."""
    issuer = require_secure_url(issuer_url, "issuer_url")
    with _LOCK:
        if issuer in _CACHE:
            return dict(_CACHE[issuer])
    doc = _download(issuer, http, timeout)
    if doc.get("issuer") != issuer:
        raise TokenError(errors.ISSUER_MISMATCH, 200)
    with _LOCK:
        _CACHE[issuer] = doc
    log.info("oidc_discovered", issuer=issuer)
    return dict(doc)


def token_url_from_issuer(issuer_url: str, **kw) -> str:
    """The discovered `token_endpoint`, validated as a secure endpoint URL."""
    endpoint = oidc_discovery(issuer_url, **kw).get("token_endpoint")
    if not isinstance(endpoint, str):
        raise TokenError(errors.DISCOVERY, 200)
    try:
        return require_secure_url(endpoint, "token_endpoint")
    except ConfigError:
        raise TokenError(errors.DISCOVERY, 200) from None
