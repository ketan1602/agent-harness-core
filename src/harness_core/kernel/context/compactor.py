"""Deterministic compaction. Messages are never dropped, so call/result pairs never split; only old unprotected tool results shrink to stubs.
Protected: the goal (first message), every non-tool message, and results of calls bound to a pending or granted approval."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from harness_core.kernel.context.tokens import estimate_tokens
from harness_core.kernel.summarize.summarizer import derive
from harness_core.logger import get_logger

log = get_logger(__name__)
SUMMARY_CHARS = 600
_NO_USAGE = {"tokens_in": 0, "tokens_out": 0, "cost": 0.0}

Summarizer = Callable[
    [str], str
]  # optional port, off by default; the caller owns where the text goes
STUB = "[tool result elided by compaction"


@dataclass(frozen=True)
class CompactionStats:
    before_tokens: int
    after_tokens: int
    stubbed: int
    protected: int
    messages: int


def _args_hashes(messages: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in messages:
        for c in m.get("tool_calls") or ():
            out[c["id"]] = hashlib.sha256(
                json.dumps(c["arguments"], sort_keys=True, default=str).encode()
            ).hexdigest()[:16]
    return out


class Compactor:
    def __init__(
        self,
        threshold_tokens: int = 24_000,
        keep_recent: int = 4,
        summarizer: Summarizer | None = None,
    ) -> None:
        self.threshold_tokens, self.keep_recent, self._summarizer = (
            threshold_tokens,
            keep_recent,
            summarizer,
        )

    def needed(self, messages: Sequence[Mapping[str, Any]]) -> bool:
        return estimate_tokens(messages) > self.threshold_tokens

    def compact(self, messages: list[Any], protected_ids: Collection[str] = ()) -> CompactionStats:
        """Stub old tool results in place, oldest first, until under the threshold. Idempotent."""
        before = estimate_tokens(messages)
        hashes = _args_hashes(messages)
        tools = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
        eligible = [
            i
            for i in tools[: max(len(tools) - self.keep_recent, 0)]
            if messages[i].get("tool_call_id") not in protected_ids
            and not str(messages[i]["content"]).startswith(STUB)
        ]
        stubbed = 0
        for i in eligible:
            if estimate_tokens(messages) <= self.threshold_tokens:
                break
            messages[i] = self._stub(
                messages[i], hashes.get(messages[i].get("tool_call_id"), "unknown")
            )
            stubbed += 1
        return CompactionStats(
            before,
            estimate_tokens(messages),
            stubbed,
            sum(messages[i].get("tool_call_id") in protected_ids for i in tools),
            len(messages),
        )

    def _stub(self, msg: Mapping[str, Any], args_hash: str) -> dict[str, Any]:
        body = str(msg["content"])
        summary = self._summary(body, msg.get("tool_call_id"))
        text = f"{STUB}: call_id={msg.get('tool_call_id')} args_hash={args_hash} size={len(body)}{summary}]"
        return {**msg, "content": text}

    def _summary(self, body: str, call_id: Any) -> str:
        """Derived summary text for a stub, or '' (the plain stub) when off or when the summarizer fails."""
        if self._summarizer is None:
            return ""
        try:
            return f" derived=true summary={derive(self._summarizer(body), SUMMARY_CHARS)}"
        except Exception as exc:  # noqa: BLE001 - any failure: keep history, stub without summary
            log.warning("summarizer_failed", call_id=call_id, error=type(exc).__name__)
            return ""

    def take_usage(self) -> dict[str, float]:
        """Token and cost use of the summarizer since the last call (zeros when none)."""
        take = getattr(self._summarizer, "take_usage", None)
        return take() if take else dict(_NO_USAGE)
