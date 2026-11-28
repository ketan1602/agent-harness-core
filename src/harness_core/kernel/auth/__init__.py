"""Vendor-neutral token acquisition for the kernel's `token_source: Callable[[], str]` seam."""

from harness_core.kernel.auth.client_credentials import ClientCredentialsTokenSource
from harness_core.kernel.auth.discovery import (
    clear_discovery_cache,
    oidc_discovery,
    token_url_from_issuer,
)
from harness_core.kernel.auth.endpoint import require_secure_url
from harness_core.kernel.auth.env import (
    AUDIENCE_ENV,
    ID_ENV,
    ISSUER_ENV,
    SCOPE_ENV,
    SECRET_ENV,
    URL_ENV,
    sources_from_env,
)
from harness_core.kernel.auth.errors import TokenError
from harness_core.kernel.auth.exchange import TokenExchangeSource

__all__ = [
    "AUDIENCE_ENV",
    "ID_ENV",
    "ISSUER_ENV",
    "SCOPE_ENV",
    "SECRET_ENV",
    "URL_ENV",
    "ClientCredentialsTokenSource",
    "TokenError",
    "TokenExchangeSource",
    "clear_discovery_cache",
    "oidc_discovery",
    "require_secure_url",
    "sources_from_env",
    "token_url_from_issuer",
]
