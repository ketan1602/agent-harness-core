"""Executes one tool call: policy decision, run, idempotent-only retry. Failures are results, not exceptions."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from harness_core.kernel.contracts import RiskTier, ToolCall, ToolResult
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.policy.danger import Dangerous
from harness_core.kernel.policy.hardline import Hardline, HardlineHit
from harness_core.kernel.protocols import Policy, ToolRegistry
from harness_core.kernel.scrub import scrub_text
from harness_core.logger import get_logger

log = get_logger(__name__)


class RetryableToolError(Exception):
    """Raised by a tool for a transient failure. Retried only if the tool is flagged idempotent."""


@dataclass
class Outcome:
    result: ToolResult
    decision: str
    attempts: int


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class ToolExecutor:
    def __init__(
        self, tools: ToolRegistry, policy: Policy, tracer: Tracer, max_retries: int = 2
    ) -> None:
        self._tools, self._policy, self._tracer, self._max_retries = (
            tools,
            policy,
            tracer,
            max_retries,
        )
        # built in and not injectable: no policy, approval or profile can swap or skip them
        self._hardline, self._danger = Hardline(), Dangerous()

    def execute(self, call: ToolCall, approved: bool = False) -> Outcome:
        """`approved` means a granted, call-bound approval was consumed by the caller. It lifts 'ask' only,
        never 'deny', and never a hardline refusal (checked first, on every path)."""
        tool = self._tools.get(call.name)
        hit = self._hardline.check(call, tool)
        if hit is not None:
            return self._refuse(call, hit)
        if tool is None:
            return Outcome(
                ToolResult(call_id=call.id, status="error", error="unknown tool"), "deny", 0
            )
        decision = self._decide(tool, call)
        if decision == "deny":
            return Outcome(
                ToolResult(
                    call_id=call.id,
                    status="error",
                    error="denied by policy" + getattr(tool, "deny_hint", ""),
                ),
                decision,
                0,
            )
        if decision == "ask" and not approved:
            return Outcome(
                ToolResult(call_id=call.id, status="error", error="awaiting approval"), decision, 0
            )
        decision = "approved" if decision == "ask" else decision
        result, attempts = self._run(tool, call)
        return Outcome(result, decision, attempts)

    def _refuse(self, call: ToolCall, hit: HardlineHit) -> Outcome:
        """Never runs the tool. The event and log carry the rule id and category only."""
        self._tracer.emit("hardline_denied", rule_id=hit.rule_id, category=hit.category)
        self._tracer.count("hardline_denied", category=hit.category)
        log.warning(
            "hardline_denied",
            rule_id=hit.rule_id,
            category=hit.category,
            run_id=self._tracer.run_id,
        )
        error = f"denied: hardline {hit.rule_id}"
        return Outcome(ToolResult(call_id=call.id, status="error", error=error), "deny", 0)

    def _decide(self, tool, call: ToolCall) -> str:
        risk_for = getattr(
            tool, "risk_for", None
        )  # optional per-call tier (e.g. shell classifies argv)
        risk = risk_for(call.arguments) if risk_for else tool.risk
        decision = self._policy.decide(call, risk)
        if decision == "allow" and risk is RiskTier.IRREVERSIBLE_WRITE:
            return "ask"  # kernel floor: a swapped-in policy can never allow an irreversible call without approval
        # dangerous floor: an allow rule alone never suffices, an approval does
        danger = self._danger.check(call, tool) if decision == "allow" else None
        if danger is not None:
            self._tracer.emit("danger_flagged", rule_id=danger.rule_id, category=danger.category)
            return "ask"
        return decision

    def _run(self, tool, call: ToolCall) -> tuple[ToolResult, int]:
        attempts = 0
        while True:
            attempts += 1
            retryable = False
            try:
                result = tool.run(call.arguments)
            except RetryableToolError as exc:
                result, retryable = (
                    ToolResult(
                        call_id=call.id, status="error", error=type(exc).__name__ + ": " + str(exc)
                    ),
                    True,
                )
            except Exception as exc:  # noqa: BLE001 - tool failure is data for the model, but never silent
                log.error(
                    "tool_exception",
                    tool=call.name,
                    error_type=type(exc).__name__,
                    run_id=self._tracer.run_id,
                )
                result = ToolResult(
                    call_id=call.id, status="error", error=f"{type(exc).__name__}: {exc}"
                )
            if not (
                result.failed and retryable and tool.idempotent and attempts <= self._max_retries
            ):
                return result, attempts
            self._tracer.emit("tool_retry", tool=call.name, attempt=attempts)


def result_fields(result: ToolResult) -> dict[str, str | int]:
    body = scrub_text((result.error if result.failed else result.content) or "")
    return {"status": result.status, "result_size": len(body), "result_hash": _digest(body)}
