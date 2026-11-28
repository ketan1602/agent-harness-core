"""Build a token source from HARNESS_OIDC_* environment variables. Missing values are loud
errors naming the variable only; the client secret is read once and never echoed."""

from __future__ import annotations

import os
from collections.abc import Mapping

import httpx

from harness_core.kernel.auth.client_credentials import ClientCredentialsTokenSource
from harness_core.kernel.auth.discovery import token_url_from_issuer
from harness_core.kernel.auth.endpoint import require_secure_url
from harness_core.kernel.provider.errors import ConfigError

URL_ENV, ISSUER_ENV = "HARNESS_OIDC_TOKEN_URL", "HARNESS_OIDC_ISSUER"
ID_ENV, SECRET_ENV = "HARNESS_OIDC_CLIENT_ID", "HARNESS_OIDC_CLIENT_SECRET"
AUDIENCE_ENV, SCOPE_ENV = "HARNESS_OIDC_AUDIENCE", "HARNESS_OIDC_SCOPE"


def _resolve_token_url(values: Mapping[str, str], http: httpx.Client | None) -> str:
    if values[URL_ENV]:
        return require_secure_url(values[URL_ENV], URL_ENV)
    require_secure_url(values[ISSUER_ENV], ISSUER_ENV)
    return token_url_from_issuer(values[ISSUER_ENV], http=http)


def sources_from_env(
    env: Mapping[str, str] | None = None, *, http: httpx.Client | None = None, **kw
) -> ClientCredentialsTokenSource:
    """A client-credentials source. HARNESS_OIDC_TOKEN_URL wins; otherwise the token endpoint is
    discovered from HARNESS_OIDC_ISSUER. Extra keywords (http, clock, skew, ...) pass through."""
    source = os.environ if env is None else env
    names = (URL_ENV, ISSUER_ENV, ID_ENV, SECRET_ENV, AUDIENCE_ENV, SCOPE_ENV)
    values = {name: source.get(name, "").strip() for name in names}
    if not values[URL_ENV] and not values[ISSUER_ENV]:
        raise ConfigError(f"{URL_ENV} (or {ISSUER_ENV}) must be set (see .env.example)")
    missing = [n for n in (ID_ENV, SECRET_ENV) if not values[n]]
    if missing:
        raise ConfigError(f"{', '.join(missing)} must be set (see .env.example)")
    url = _resolve_token_url(values, http)
    return ClientCredentialsTokenSource(
        url,
        values[ID_ENV],
        values[SECRET_ENV],
        audience=values[AUDIENCE_ENV] or None,
        scope=values[SCOPE_ENV] or None,
        http=http,
        **kw,
    )
