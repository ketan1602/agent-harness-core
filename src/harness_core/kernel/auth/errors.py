"""Typed token failure. Carries a kind and an HTTP status only: never a response body, the
client secret, a subject token or an access token."""

from __future__ import annotations

TIMEOUT, UNREACHABLE = "timeout", "unreachable"
REJECTED, SERVER_ERROR = "rejected", "server_error"
INVALID_RESPONSE, MISSING_TOKEN = "invalid_response", "missing_token"
BAD_TOKEN_TYPE, BAD_EXPIRY = "bad_token_type", "bad_expiry"
SUBJECT_TOKEN, ISSUER_MISMATCH, DISCOVERY = "subject_token", "issuer_mismatch", "discovery"
RETRYABLE = frozenset({TIMEOUT, UNREACHABLE, SERVER_ERROR})


class TokenError(RuntimeError):
    def __init__(self, kind: str, status: int | None = None) -> None:
        super().__init__(f"token error: {kind} (status={status})")
        self.kind, self.status = kind, status

    @property
    def retryable(self) -> bool:
        return self.kind in RETRYABLE
