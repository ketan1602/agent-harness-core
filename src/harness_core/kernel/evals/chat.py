"""The slice of a chat client the eval helpers depend on. Satisfied by shape, so this package
imports without any provider; the client is always injected."""

from __future__ import annotations

from typing import Any, Protocol


class ChatCompletion(Protocol):
    message: dict[str, Any]
    finish_reason: str
    tokens_in: int
    tokens_out: int


class ChatClient(Protocol):
    def complete(
        self, messages: list[dict[str, Any]], max_tokens: int = ..., **extra: Any
    ) -> ChatCompletion: ...
