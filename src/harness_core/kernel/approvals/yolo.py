"""YOLO: a DEVELOPMENT CONVENIENCE that skips the approval prompt. Never enable it in production.

Both classes are enabled only by an explicit `enabled=True` or by `HARNESS_YOLO=1` (the exact value
`1`; any other spelling is off). Every bypass is audited: a warning log and an `approval.yolo_bypass`
event. If the event cannot be recorded the exception propagates and nothing is granted or allowed.

`YoloPrompter` is the real bypass. It is a Prompter that answers `grant` at once, so every call that
needs approval (rule-level ask, irreversible tier, dangerous pattern) is auto-approved through the
normal approval machinery: `approvals.decide(...)` under a distinct approver id, with single use,
call-hash binding, expiry and the self-approval floor all still applying. The executor then runs its
checks unchanged on the resumed call, so a hardline refusal, a plain `deny` and an unknown tool stay
refused. The event carries the tool name, risk tier and request id only, never the arguments.

`YoloPolicy` is a narrower, backward-compatible Policy wrapper. It turns only a policy's rule-level
`ask` into `allow`. It does NOT bypass the executor's irreversible-tier floor or its dangerous-call
floor: those turn the `allow` back into an approval request. Use `YoloPrompter` for a real bypass.
"""

from __future__ import annotations

import itertools
import os
import time
from collections.abc import Mapping

from harness_core.kernel.approvals.prompt import Answer, ApprovalPrompt
from harness_core.kernel.contracts import RiskTier, ToolCall, TraceEvent
from harness_core.kernel.protocols import Decision, Policy, Telemetry
from harness_core.logger import get_logger

log = get_logger(__name__)
YOLO_ENV = "HARNESS_YOLO"
BYPASS_EVENT = "approval.yolo_bypass"
YOLO_APPROVER = "yolo-auto"


def yolo_from_env(env: Mapping[str, str] | None = None) -> bool:
    return (os.environ if env is None else env).get(YOLO_ENV) == "1"


def _resolve(enabled: bool | None) -> bool:
    if enabled is not None and not isinstance(enabled, bool):
        raise TypeError("enabled must be True, False or None (None reads HARNESS_YOLO)")
    return yolo_from_env() if enabled is None else enabled


class _Audit:
    """Warning log, event and counter for one bypass. Emits first, so a failing sink fails closed."""

    def __init__(self, run_id: str, telemetry: Telemetry | None) -> None:
        self._run_id, self._telemetry, self._seq = run_id, telemetry, itertools.count()

    def bypass(self, **fields: str) -> None:
        if self._telemetry is not None:
            event = TraceEvent(
                run_id=self._run_id,
                seq=next(self._seq),
                ts=time.time(),
                kind=BYPASS_EVENT,
                fields=fields,
            )
            self._telemetry.emit(event)
            labels = {k: v for k, v in fields.items() if k != "request_id"}
            self._telemetry.count("approval_yolo_bypass", **labels)
        log.warning("yolo_bypass", **fields)


class YoloPrompter:
    """Answers `grant` without asking anyone, and `deny` when not enabled."""

    def __init__(self, enabled: bool | None = None, telemetry: Telemetry | None = None) -> None:
        self.enabled = _resolve(enabled)
        self._audit = _Audit("yolo", telemetry)
        if self.enabled:
            log.warning("yolo_enabled", env=YOLO_ENV)

    def ask(self, summary: ApprovalPrompt, timeout_s: float) -> Answer:
        if not self.enabled:
            return "deny"
        self._audit.bypass(tool=summary.tool, risk=summary.risk, request_id=summary.request_id)
        return "grant"


class YoloPolicy:
    def __init__(
        self, inner: Policy, enabled: bool | None = None, telemetry: Telemetry | None = None
    ) -> None:
        self._inner, self.enabled = inner, _resolve(enabled)
        self._audit = _Audit("policy", telemetry)
        if self.enabled:
            log.warning("yolo_enabled", env=YOLO_ENV)

    def decide(self, call: ToolCall, risk: RiskTier) -> Decision:
        decision = self._inner.decide(call, risk)
        if decision != "ask" or not self.enabled:
            return decision
        self._audit.bypass(tool=call.name, risk=str(risk))
        return "allow"
