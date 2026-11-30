"""One token-endpoint round trip, failing closed. Every failure is a TokenError carrying a kind
and a status; the response body is parsed but never copied into an exception or a log."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import httpx

from harness_core.kernel.auth import errors as e
from harness_core.kernel.auth.errors import TokenError


@dataclass(frozen=True)
class Grant:
    access_token: str = field(repr=False)
    lifetime: float


def _token(body: dict) -> str:
    token = body.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise TokenError(e.MISSING_TOKEN, 200)
    return token


def _check_type(body: dict) -> None:
    kind = body.get("token_type")
    if not isinstance(kind, str) or kind.lower() != "bearer":
        raise TokenError(e.BAD_TOKEN_TYPE, 200)


def _lifetime(body: dict) -> float:
    value = body.get("expires_in")
    ok = isinstance(value, int | float) and not isinstance(value, bool)
    if not ok or not math.isfinite(value) or value <= 0:
        raise TokenError(e.BAD_EXPIRY, 200)
    return float(value)


def parse_grant(response: httpx.Response) -> Grant:
    try:
        body = response.json()
    except ValueError:
        raise TokenError(e.INVALID_RESPONSE, 200) from None
    if not isinstance(body, dict):
        raise TokenError(e.INVALID_RESPONSE, 200)
    token = _token(body)
    _check_type(body)
    return Grant(token, _lifetime(body))


def request_grant(
    http: httpx.Client, url: str, form: dict[str, str], headers: dict[str, str]
) -> Grant:
    try:
        response = http.post(url, data=form, headers=headers)
    except httpx.TimeoutException:
        raise TokenError(e.TIMEOUT) from None
    except httpx.HTTPError:
        raise TokenError(e.UNREACHABLE) from None
    if response.status_code != 200:
        kind = e.SERVER_ERROR if response.status_code >= 500 else e.REJECTED
        raise TokenError(kind, response.status_code)
    return parse_grant(response)
