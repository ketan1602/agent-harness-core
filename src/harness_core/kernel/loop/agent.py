"""AgentLoop: assemble messages, call the provider, execute tool calls, append results, until no calls or a limit."""

from __future__ import annotations

import time
import uuid
from typing import Any

from harness_core.kernel.context import Compactor
from harness_core.kernel.loop import result as r
from harness_core.kernel.loop.calls import CallsMixin
from harness_core.kernel.loop.executor import ToolExecutor
from harness_core.kernel.loop.hooks import RunHooks
from harness_core.kernel.loop.limits import Clock, Limits, StuckDetector
from harness_core.kernel.loop.reply import Parsed, parse_reply
from harness_core.kernel.loop.resume import ResumeMixin
from harness_core.kernel.loop.tracer import Tracer
from harness_core.kernel.loop.verify import VerifyGate
from harness_core.kernel.protocols import (
    Approvals,
    CheckpointStore,
    Policy,
    Provider,
    Telemetry,
    ToolRegistry,
)
from harness_core.kernel.scrub import scrub_text


class AgentLoop(ResumeMixin, CallsMixin):
    def __init__(
        self,
        provider: Provider,
        tools: ToolRegistry,
        policy: Policy,
        telemetry: Telemetry,
        limits: Limits | None = None,
        stuck: StuckDetector | None = None,
        clock: Clock = time.time,
        max_retries: int = 2,
        content: Any = None,
        approvals: Approvals | None = None,
        verify: VerifyGate | None = None,
        compactor: Compactor | None = None,
        checkpoints: CheckpointStore | None = None,
    ) -> None:
        self._compactor, self._checkpoints = compactor, checkpoints
        self._verify = verify
        self._approvals = approvals
        self._provider, self._tools = provider, tools
        self._policy, self._telemetry = policy, telemetry
        self._limits = limits or Limits()
        self._stuck_template, self._clock = stuck, clock
        self._max_retries, self._content = max_retries, content

    def run(self, task: str, run_id: str | None = None, actor: str = "agent") -> r.RunResult:
        res = r.RunResult(run_id or uuid.uuid4().hex, r.STOPPED, "", actor=actor)
        self._bind(res)
        self._add(res, {"role": "user", "content": task})
        self._tracer.emit("run_started", tool_count=len(self._tools.specs()))
        return self._finish(res, self._loop(res))

    def _bind(self, res: r.RunResult) -> None:
        self._tracer = Tracer(self._telemetry, res.run_id, self._clock, res.trace_seq)
        self._stuck_now = self._stuck_template.fresh() if self._stuck_template else StuckDetector()
        self._hooks = RunHooks(self._tracer, self._limits, self._compactor, self._checkpoints)
        self._exec = ToolExecutor(self._tools, self._policy, self._tracer, self._max_retries)
        self._start = self._clock()

    def _finish(self, res: r.RunResult, stop: tuple[str, str]) -> r.RunResult:
        res.status, res.stop_reason = stop
        self._tracer.emit(
            "run_stopped",
            status=res.status,
            stop_reason=res.stop_reason,
            steps=res.steps,
            cost=res.cost,
            tokens_in=res.tokens_in,
            tokens_out=res.tokens_out,
        )
        self._tracer.count("agent_runs", status=res.status)
        res.trace_seq = self._tracer.seq
        self._hooks.checkpoint(res)
        return res

    def _add(self, res: r.RunResult, message: dict) -> None:
        res.messages.append(message)
        if self._content:
            self._content.record(res.run_id, len(res.messages), message)

    def _limit_stop(self, res: r.RunResult, malformed: int) -> str | None:
        elapsed = self._clock() - self._start
        reason = self._limits.breached(res.steps, res.cost, elapsed, res.tokens_in + res.tokens_out)
        if reason is None and malformed >= self._limits.max_malformed:
            reason = r.MALFORMED
        if reason:
            self._tracer.emit("limit", reason=reason, steps=res.steps, cost=res.cost)
            self._tracer.count("agent_limit_stops", reason=reason)
        return reason

    def _loop(self, res: r.RunResult) -> tuple[str, str]:
        malformed = 0
        while not (reason := self._limit_stop(res, malformed)):
            self._hooks.before_model(res)
            reply = self._provider.complete(res.messages, self._tools.specs())
            res.steps += 1
            parsed = parse_reply(reply, res.steps)
            if parsed is None:
                malformed += 1
                self._tracer.emit("malformed_reply", step=res.steps, consecutive=malformed)
                continue
            malformed = 0
            stop = self._on_reply(res, parsed)
            self._hooks.checkpoint(res)
            if stop:
                return stop
        return r.STOPPED, reason

    def _on_reply(self, res: r.RunResult, p: Parsed) -> tuple[str, str] | None:
        res.cost += p.cost
        res.tokens_in += p.tokens_in
        res.tokens_out += p.tokens_out
        res.add_repairs(p.repairs)
        self._tracer.emit(
            "model_call",
            step=res.steps,
            tokens_in=p.tokens_in,
            tokens_out=p.tokens_out,
            cost=p.cost,
            tool_calls=len(p.calls),
            repairs=len(p.repairs),
        )
        message = {
            "role": "assistant",
            "content": scrub_text(p.content),
            "tool_calls": [c.model_dump() for c in p.calls],
        }
        self._add(res, message)
        if p.calls:
            return self._run_calls(res, p.calls)
        if self._verify:
            return self._verify.review(res, self._tracer, lambda m: self._add(res, m))
        return r.COMPLETED, r.NO_TOOL_CALLS
