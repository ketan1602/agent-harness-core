"""Lock-wrapped collaborators for children that run on threads. Each wrapper serialises every
call to the inner object, so the inner object needs no thread safety of its own."""

from __future__ import annotations

import threading

from harness_core.kernel.loop import Tracer


class LockedApprovals:
    """One lock over the whole approvals protocol: request, status, decide and consume cannot
    interleave, so a single-use grant can be consumed by exactly one racing caller."""

    def __init__(self, inner) -> None:
        self._inner, self._lock = inner, threading.RLock()

    def request(self, run_id, call, actor):
        with self._lock:
            return self._inner.request(run_id, call, actor)

    def status(self, request_id):
        with self._lock:
            return self._inner.status(request_id)

    def decide(self, request_id, approver, granted):
        with self._lock:
            return self._inner.decide(request_id, approver, granted)

    def consume(self, request_id, call):
        with self._lock:
            return self._inner.consume(request_id, call)


class LockedTelemetry:
    def __init__(self, inner) -> None:
        self._inner, self._lock = inner, threading.RLock()

    def emit(self, event) -> None:
        with self._lock:
            self._inner.emit(event)

    def count(self, name, value=1, **labels) -> None:
        with self._lock:
            self._inner.count(name, value, **labels)


class LockedProvider:
    """Serialises model calls. Only for a provider that is not thread-safe: it removes the
    overlap between children, so spawn_many uses it only on request."""

    def __init__(self, inner) -> None:
        self._inner, self._lock = inner, threading.Lock()

    def complete(self, messages, tools):
        with self._lock:
            return self._inner.complete(messages, tools)


class LockedTracer(Tracer):
    """A Tracer whose sequence number is assigned atomically when several children emit
    parent-run events at once."""

    def __init__(self, *args, **kw) -> None:
        super().__init__(*args, **kw)
        self._seq_lock = threading.Lock()

    def emit(self, kind, **fields) -> None:
        with self._seq_lock:
            super().emit(kind, **fields)
