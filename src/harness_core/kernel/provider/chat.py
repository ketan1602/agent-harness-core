"""ChatClient: a small OpenAI-compatible chat client for callers that want the raw message.

No retry or repair (use OpenAICompatProvider for the kernel loop). Holds no key of its own,
only a credential callable; by default LLM_API_KEY.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import httpx

from harness_core.kernel.provider.config import load_settings
from harness_core.kernel.provider.transport import Transport
from harness_core.kernel.provider.transports import build_transport, resolve_transport
from harness_core.kernel.provider.wire import to_wire

MIN_COMPLETION_TOKENS = 2048  # reasoning models often spend the budget before answering


@dataclass(frozen=True)
class Completion:
    message: dict
    finish_reason: str
    tokens_in: int
    tokens_out: int


class ChatClient:
    def __init__(
        self,
        base_url: str,
        token_source: Callable[[], str],
        model: str,
        client: httpx.Client | None = None,
        timeout: float = 120.0,
        transport: Transport | None = None,
    ) -> None:
        self.model = model
        self._send = resolve_transport(transport, base_url, token_source, client, timeout)

    @classmethod
    def from_env(
        cls,
        token_source: Callable[[], str] | None = None,
        env: Mapping[str, str] | None = None,
        transport: Transport | None = None,
    ) -> ChatClient:
        """LLM_BASE_URL and LLM_MODEL are required; LLM_API_KEY unless token_source is given.
        LLM_TRANSPORT (httpx|openai) picks the transport unless one is passed."""
        s = load_settings(env, require_key=token_source is None)
        token = token_source or (lambda: s.api_key)
        return cls(
            s.base_url,
            token,
            s.model,
            transport=transport or build_transport(s.transport, s.base_url, token),
        )

    def complete(
        self, messages: list[dict], max_tokens: int = MIN_COMPLETION_TOKENS, **extra
    ) -> Completion:
        body = {
            "model": self.model,
            "messages": to_wire(messages),
            "max_tokens": max(max_tokens, MIN_COMPLETION_TOKENS),
            **extra,
        }
        data = self._send(body)
        choice, usage = data["choices"][0], data.get("usage") or {}
        return Completion(
            choice["message"],
            choice.get("finish_reason") or "",
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
        )
