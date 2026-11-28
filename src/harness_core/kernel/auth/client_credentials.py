"""OAuth 2.0 client-credentials grant (RFC 6749 section 4.4) as a `() -> str` token source."""

from __future__ import annotations

from harness_core.kernel.auth.base import GrantTokenSource


class ClientCredentialsTokenSource(GrantTokenSource):
    """Callable bearer-token source for the `token_source` seam. Thread-safe; caches until
    `expires_in` minus `skew`; one refresh under any number of concurrent callers."""

    grant_type = "client_credentials"

    def __call__(self) -> str:
        return self._acquire("", {})
