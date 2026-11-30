"""Call metadata only: no prompts, no replies, no credentials, no URLs."""
from __future__ import annotations

import threading


class CallRecorder:
    def __init__(self, max_calls_per_scope: int | None = None) -> None:
        self.max_calls_per_scope = max_calls_per_scope
        self._lock = threading.Lock()
        self._scope = "default"
        self._calls: list[dict] = []
        self._cap_hits = 0

    def begin(self, scope: str) -> None:
        with self._lock:
            self._scope = scope

    def at_cap(self) -> bool:
        cap = self.max_calls_per_scope
        refused = cap is not None and len(self.calls_in_scope(self._scope)) >= cap
        if refused:
            with self._lock:
                self._cap_hits += 1
        return refused

    def record(self, *, model: str | None, stream: bool, status: int, usage: dict | None = None,
               latency: float = 0.0, error: str | None = None) -> None:
        usage = usage or {}
        with self._lock:
            self._calls.append({
                "scope": self._scope, "model": model, "stream": stream, "status": status,
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "latency_seconds": round(latency, 4), "error": error})

    def calls_in_scope(self, scope: str) -> list[dict]:
        with self._lock:
            return [dict(c) for c in self._calls if c["scope"] == scope]

    def summary(self) -> dict:
        with self._lock:
            calls = list(self._calls)
        totals = [c["total_tokens"] for c in calls if c["total_tokens"] is not None]
        return {"calls": len(calls), "errors": sum(c["error"] is not None for c in calls),
                "streamed": sum(c["stream"] for c in calls),
                "cap": self.max_calls_per_scope, "cap_hits": self._cap_hits,
                "total_tokens": sum(totals) if totals else None,
                "latency_seconds": round(sum(c["latency_seconds"] for c in calls), 4)}
