"""The transport seam and its default: one authenticated JSON POST over httpx.

A Transport takes the request body and returns the parsed response dict, raising ProviderError
with a classified kind. Shared by ChatClient and OpenAICompatProvider so both fail the same way.
The credential is read per request from the token source and is never logged or put in an
exception. The client identifies itself exactly as httpx does by default; nothing is overridden.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from harness_core.kernel.provider.errors import (
    MALFORMED,
    TIMEOUT,
    UNREACHABLE,
    ProviderError,
    classify,
)

Transport = Callable[[dict[str, Any]], dict[str, Any]]


def post_chat(
    client: httpx.Client, url: str, token_source: Callable[[], str], body: dict[str, Any]
) -> dict[str, Any]:
    try:
        response = client.post(
            url, json=body, headers={"Authorization": f"Bearer {token_source()}"}
        )
    except httpx.TimeoutException as exc:
        raise ProviderError(TIMEOUT) from exc
    except httpx.TransportError as exc:
        raise ProviderError(UNREACHABLE) from exc
    try:
        data = response.json()
    except ValueError:
        data = None
    if response.status_code != 200:
        raise classify(response.status_code, data, response.headers)
    if not isinstance(data, dict) or not data.get("choices"):
        raise ProviderError(MALFORMED, 200)
    return data


def httpx_transport(client: httpx.Client, url: str, token_source: Callable[[], str]) -> Transport:
    return lambda body: post_chat(client, url, token_source, body)
