"""OpenAICompatProvider: the kernel Provider over any OpenAI-compatible chat endpoint.

Holds no key of its own, only a credential callable. Normalises tool calls, classifies and
retries transient failures, and makes at most one repair retry for a malformed final reply.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

from harness_core.kernel.provider.chat import MIN_COMPLETION_TOKENS
from harness_core.kernel.provider.config import load_settings
from harness_core.kernel.provider.repair import REPAIR_PROMPT, repair_content, repair_tool_calls
from harness_core.kernel.provider.retry import RetryPolicy, with_retry
from harness_core.kernel.provider.transport import Transport
from harness_core.kernel.provider.transports import build_transport, resolve_transport
from harness_core.kernel.provider.usage import Usage, parse_usage
from harness_core.kernel.provider.wire import to_wire
from harness_core.logger import get_logger

log = get_logger(__name__)


class OpenAICompatProvider:
    def __init__(
        self,
        base_url: str,
        token_source: Callable[[], str],
        model: str,
        *,
        client: httpx.Client | None = None,
        retry: RetryPolicy | None = None,
        final_check: Callable[[str], bool] | None = None,
        max_tokens: int = MIN_COMPLETION_TOKENS,
        timeout: float = 120.0,
        transport: Transport | None = None,
    ) -> None:
        self.model, self._final_check = model, final_check
        self._retry, self._max_tokens = (
            retry or RetryPolicy(),
            max(max_tokens, MIN_COMPLETION_TOKENS),
        )
        self._send = resolve_transport(transport, base_url, token_source, client, timeout)

    @classmethod
    def from_env(
        cls,
        token_source: Callable[[], str] | None = None,
        env: Mapping[str, str] | None = None,
        **kw: Any,
    ) -> OpenAICompatProvider:
        """LLM_BASE_URL and LLM_MODEL are required; LLM_API_KEY unless token_source is given.
        LLM_TRANSPORT (httpx|openai) picks the transport unless one is passed."""
        s = load_settings(env, require_key=token_source is None)
        token = token_source or (lambda: s.api_key)
        kw["transport"] = kw.get("transport") or build_transport(s.transport, s.base_url, token)
        return cls(s.base_url, token, s.model, **kw)

    def _body(
        self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": to_wire(messages),
            "temperature": 0,
            "max_tokens": self._max_tokens,
        }
        if tools:
            body["tools"] = [
                dict(t) if "function" in t else {"type": "function", "function": dict(t)}
                for t in tools
            ]
        return body

    def _call(self, body: dict[str, Any]) -> tuple[dict[str, Any], Usage]:
        data = with_retry(lambda: self._send(body), self._retry)
        return data["choices"][0], parse_usage(data)

    def complete(
        self, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]]
    ) -> Mapping[str, Any]:
        body, kinds, total, repaired = self._body(messages, tools), [], Usage(), False
        while True:
            choice, usage = self._call(body)
            total = total.add(usage)
            message = choice.get("message") or {}
            calls, call_kinds = repair_tool_calls(message, tools)
            content, content_kinds = repair_content(message.get("content") or "")
            kinds += call_kinds + content_kinds
            if calls or self._final_check is None or self._final_check(content) or repaired:
                break
            repaired = True  # one repair retry, capped at one
            log.info("final_reply_repair_retry")
            reply = {"role": "assistant", "content": message.get("content") or ""}
            body = {
                **body,
                "messages": [*body["messages"], reply, {"role": "user", "content": REPAIR_PROMPT}],
            }
        log.info(
            "provider_complete",
            model=self.model,
            tokens_in=total.tokens_in,
            tokens_out=total.tokens_out,
            normalizations=kinds,
            repaired=repaired,
        )
        return {
            "message": message,
            "content": content,
            "tool_calls": calls,
            "finish_reason": choice.get("finish_reason") or "",
            "usage": total.as_dict(),
            "normalizations": kinds,
        }
