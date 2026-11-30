"""Interactive approval driver: run, prompt a human at every approval stop, decide, resume.

A grant lets the exact call run once (call-hash bound, single use, as for any approval). A deny and a
timeout both decide `granted=False`; the model then sees the call fail with "denied by approver"
and the run continues. What distinguishes a timeout is the `approval_prompt` trace event
(`outcome=timeout`) and the `approval_prompts` counter. If the approval expired while the human was
answering, nothing is granted: the run ends with `approval_expired`. Anything other than an explicit
grant is a deny. The approver must differ from the run's actor.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from harness_core.kernel.approvals.memory import ApprovalRefused
from harness_core.kernel.approvals.prompt import Prompter, build_prompt
from harness_core.kernel.approvals.yolo import YOLO_APPROVER, YOLO_ENV, YoloPrompter
from harness_core.kernel.contracts import ToolCall
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.protocols import Approvals, Telemetry, ToolRegistry
from harness_core.logger import get_logger

log = get_logger(__name__)
_GRANTED = {"grant": True, "deny": False, "timeout": False}


def _risk_of(tools: ToolRegistry | None, call: ToolCall) -> str:
    tool = tools.get(call.name) if tools is not None else None
    if tool is None:
        return "unknown"
    risk_for = getattr(tool, "risk_for", None)
    return str(risk_for(call.arguments) if risk_for else tool.risk)


def _answer(prompter: Prompter, prompt, timeout_s: float, request_id: str) -> str:
    answer = prompter.ask(prompt, timeout_s)
    if answer not in _GRANTED:
        log.warning("approval_prompt_unknown_answer", request_id=request_id)
        return "deny"
    return answer


def _decide(approvals: Approvals, request_id: str, approver: str, answer: str) -> str:
    """Records the decision. A request that expired meanwhile is reported as `expired`, not granted."""
    try:
        approvals.decide(request_id, approver, _GRANTED[answer])
    except ApprovalRefused:
        if approvals.status(request_id).status != "expired":
            raise  # self-approval or an already decided request: surface it
        return "expired"
    return answer


def _report(res: r.RunResult, telemetry: Telemetry | None, outcome: str, tool: str) -> None:
    log.info(
        "approval_prompt", run_id=res.run_id, request_id=res.approval_request_id, outcome=outcome
    )
    if telemetry is None:
        return
    tracer = Tracer(telemetry, res.run_id, time.time, res.trace_seq)
    tracer.emit("approval_prompt", request_id=res.approval_request_id, outcome=outcome, tool=tool)
    tracer.count("approval_prompts", outcome=outcome)
    res.trace_seq = tracer.seq


def run_interactive(
    loop,
    task: str,
    prompter: Prompter,
    approvals: Approvals,
    approver: str,
    timeout_s: float = 300.0,
    *,
    tools: ToolRegistry | None = None,
    rule_for: Callable[[ToolCall], str | None] | None = None,
    telemetry: Telemetry | None = None,
    **run_kw: Any,
) -> r.RunResult:
    """`tools` supplies the risk tier shown in the prompt, `rule_for` the governing rule text."""
    res = loop.run(task, **run_kw)
    while res.status == r.AWAITING_APPROVAL and res.pending is not None:
        pend = res.pending
        if not approver or approver == res.actor:
            raise ApprovalRefused("the approver must be an identity other than the run's actor")
        prompt = build_prompt(
            pend.request_id,
            pend.call.name,
            _risk_of(tools, pend.call),
            pend.call.arguments,
            rule_for(pend.call) if rule_for else None,
        )
        answer = _answer(prompter, prompt, timeout_s, pend.request_id)
        outcome = _decide(approvals, pend.request_id, approver, answer)
        _report(res, telemetry, outcome, pend.call.name)
        res = loop.resume(res)
        if res.pending is not None and res.pending.request_id == pend.request_id:
            raise RuntimeError("approval still pending after a decision")
    return res


def run_yolo(
    loop,
    task: str,
    approvals: Approvals,
    *,
    approver: str = YOLO_APPROVER,
    enabled: bool | None = None,
    telemetry: Telemetry | None = None,
    **kw: Any,
) -> r.RunResult:
    """Runs with every approval auto-granted (development only). Loud error unless YOLO is enabled.

    The grants go through `approvals.decide` as `approver`, so the usual floors all still apply and
    the executor's hardline and deny checks run unchanged. `kw` goes to `run_interactive`."""
    prompter = YoloPrompter(enabled, telemetry)
    if not prompter.enabled:
        raise RuntimeError(f"YOLO is not enabled: pass enabled=True or set {YOLO_ENV}=1")
    return run_interactive(loop, task, prompter, approvals, approver, telemetry=telemetry, **kw)
