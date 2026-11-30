# Adapted from agent-harness-core v1.5.1, src/harness_core/failure_classifier.py (table + dispatch).
"""Provider error classes.

Replies use the common error shape {"error": {"type": ..., "message": ...}}. Exceptions carry
the class, status and error type only; never the message body, which could echo content.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

RATE_LIMIT, TIMEOUT, UNREACHABLE = "rate_limit", "timeout", "provider_unreachable"
MALFORMED, OVERFLOW = "malformed_response", "context_overflow"
AUTH, FORBIDDEN, BAD_REQUEST, UNKNOWN = "auth", "forbidden", "bad_request", "unknown"
RETRYABLE = frozenset({RATE_LIMIT, TIMEOUT, UNREACHABLE})
_OVERFLOW_MARKERS = ("context", "too long", "too many tokens", "maximum")


class ConfigError(ValueError):
    """A required setting is missing. Names the variables, never their values."""


class ProviderError(RuntimeError):
    def __init__(
        self,
        kind: str,
        status: int | None = None,
        error_type: str = "",
        retry_after: float | None = None,
    ) -> None:
        super().__init__(f"provider error: {kind} (status={status}, type={error_type})")
        self.kind, self.status, self.error_type, self.retry_after = (
            kind,
            status,
            error_type,
            retry_after,
        )

    @property
    def retryable(self) -> bool:
        return self.kind in RETRYABLE


@dataclass(frozen=True)
class _Failure:
    status: int
    error_type: str
    message: str


def _bad_request(f: _Failure) -> str:
    text = f"{f.error_type} {f.message}".lower()
    return OVERFLOW if any(m in text for m in _OVERFLOW_MARKERS) else BAD_REQUEST


_BY_STATUS: dict[int, Callable[[_Failure], str]] = {
    400: _bad_request,
    401: lambda f: AUTH,
    403: lambda f: FORBIDDEN,
    408: lambda f: TIMEOUT,
    413: lambda f: OVERFLOW,
    429: lambda f: RATE_LIMIT,
    502: lambda f: UNREACHABLE,
    503: lambda f: UNREACHABLE,
    504: lambda f: TIMEOUT,
}


def _retry_after(headers: Mapping[str, str]) -> float | None:
    try:
        return max(0.0, float(headers.get("retry-after", "")))
    except ValueError:
        return None


def classify(status: int, body: object, headers: Mapping[str, str]) -> ProviderError:
    err = body.get("error") if isinstance(body, dict) else None
    err = err if isinstance(err, dict) else {}
    failure = _Failure(status, str(err.get("type", "")), str(err.get("message", "")))
    kind = _BY_STATUS.get(status, lambda f: UNKNOWN)(failure)
    after = _retry_after(headers) if kind == RATE_LIMIT else None
    return ProviderError(kind, status, failure.error_type, after)
