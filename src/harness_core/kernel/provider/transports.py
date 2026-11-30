"""Transport registry: pick a transport by name (LLM_TRANSPORT) or fall back to httpx."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from harness_core.kernel.provider.config import TRANSPORT_ENV, chat_url
from harness_core.kernel.provider.errors import ConfigError
from harness_core.kernel.provider.sdk import sdk_transport
from harness_core.kernel.provider.transport import Transport, httpx_transport

Factory = Callable[[str, Callable[[], str], float], Transport]


def _httpx(base_url: str, token_source: Callable[[], str], timeout: float) -> Transport:
    return httpx_transport(httpx.Client(timeout=timeout), chat_url(base_url), token_source)


TRANSPORTS: dict[str, Factory] = {"httpx": _httpx, "openai": sdk_transport}


def build_transport(
    name: str, base_url: str, token_source: Callable[[], str], timeout: float = 120.0
) -> Transport:
    factory = TRANSPORTS.get(name)
    if factory is None:
        allowed = ", ".join(sorted(TRANSPORTS))
        raise ConfigError(f"{TRANSPORT_ENV} must be one of: {allowed}")
    return factory(base_url, token_source, timeout)


def resolve_transport(
    transport: Transport | None,
    base_url: str,
    token_source: Callable[[], str],
    client: httpx.Client | None,
    timeout: float,
) -> Transport:
    """An explicit transport wins; otherwise httpx over the given or a new client."""
    if transport is not None:
        return transport
    client = client or httpx.Client(timeout=timeout)
    return httpx_transport(client, chat_url(base_url), token_source)
