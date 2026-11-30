"""OAuth 2.0 Token Exchange (RFC 8693): trade a subject token for one for another audience."""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from harness_core.kernel.auth import errors
from harness_core.kernel.auth.base import GrantTokenSource
from harness_core.kernel.auth.errors import TokenError
from harness_core.kernel.provider.errors import ConfigError

EXCHANGE_GRANT = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:access_token"


class TokenExchangeSource(GrantTokenSource):
    """The cache is keyed by a digest of the subject token, so a new subject token (for example
    a refreshed user token) invalidates the exchanged token. The subject token is sent in the
    form body only and is never logged."""

    grant_type = EXCHANGE_GRANT

    def __init__(
        self,
        token_url: str,
        client_id: str,
        client_secret: str,
        subject_token_source: Callable[[], str],
        *,
        audience: str,
        subject_token_type: str = ACCESS_TOKEN_TYPE,
        **kw,
    ) -> None:
        if not audience:
            raise ConfigError("audience must be non-empty for a token exchange")
        super().__init__(token_url, client_id, client_secret, audience=audience, **kw)
        self._subject, self._subject_type = subject_token_source, subject_token_type

    def __call__(self) -> str:
        subject = self._subject()
        if not isinstance(subject, str) or not subject.strip():
            raise TokenError(errors.SUBJECT_TOKEN)
        key = hashlib.sha256(subject.encode()).hexdigest()
        params = {"subject_token": subject, "subject_token_type": self._subject_type}
        return self._acquire(key, params)
