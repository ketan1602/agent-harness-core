"""Approval expiry: a request still pending after its time-to-live is expired, never grantable.

`ExpiringApprovals` wraps any Approvals implementation and delegates everything to it, so the
self-approval floor, single use and call-hash binding are the inner implementation's own.
Expiry is evaluated lazily on each call (no background thread) and fails closed:

- a request is expired once `age >= ttl_s` (exactly `ttl_s` seconds old is already expired);
- `status()` reports `expired`, `decide()` raises `ApprovalRefused`, `consume()` returns False;
- expiry is sticky: once a request has been seen expired, a clock that moves back cannot revive it;
- a request already decided (granted, denied, consumed) is never expired; a grant made before
  the deadline stays consumable once, exactly as before;
- a pending request this wrapper never saw being created (for example one persisted by another
  process) has no known birth time, so it is reported expired.
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable, Mapping

from harness_core.kernel.approvals.memory import ApprovalRefused
from harness_core.kernel.contracts import ApprovalRequest, ToolCall
from harness_core.kernel.protocols import Approvals

TTL_ENV = "HARNESS_APPROVAL_TIMEOUT_S"
DEFAULT_TTL_S = 300.0


def _valid_ttl(value: float, source: str) -> float:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{source} must be a positive, finite number of seconds")
    return value


def ttl_from_env(env: Mapping[str, str] | None = None) -> float:
    """Seconds from HARNESS_APPROVAL_TIMEOUT_S, or 300 when unset. A bad value is a loud error."""
    raw = (os.environ if env is None else env).get(TTL_ENV)
    if raw is None:
        return DEFAULT_TTL_S
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{TTL_ENV} must be a positive number of seconds") from None
    return _valid_ttl(value, TTL_ENV)


class ExpiringApprovals:
    def __init__(
        self,
        inner: Approvals,
        ttl_s: float = DEFAULT_TTL_S,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._inner, self._clock = inner, clock
        self._ttl = _valid_ttl(float(ttl_s), "ttl_s")
        self._born: dict[str, float] = {}
        self._expired: set[str] = set()

    def request(self, run_id: str, call: ToolCall, actor: str) -> ApprovalRequest:
        req = self._inner.request(run_id, call, actor)
        self._born[req.id] = self._clock()
        return req

    def status(self, request_id: str) -> ApprovalRequest:
        req = self._inner.status(request_id)
        if self._is_expired(req):
            return req.model_copy(update={"status": "expired"})
        return req

    def decide(self, request_id: str, approver: str, granted: bool) -> ApprovalRequest:
        if self._is_expired(self._inner.status(request_id)):
            raise ApprovalRefused("request expired")
        return self._inner.decide(request_id, approver, granted)

    def consume(self, request_id: str, call: ToolCall) -> bool:
        if self._is_expired(self._inner.status(request_id)):
            return False
        return self._inner.consume(request_id, call)

    def _is_expired(self, req: ApprovalRequest) -> bool:
        if req.status != "pending":
            return False  # expiry never applies to a request already decided
        if req.id in self._expired:
            return True
        born = self._born.get(req.id)
        if born is None or self._clock() - born >= self._ttl:
            self._expired.add(req.id)
            return True
        return False
