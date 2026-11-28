"""Sandbox observation harness: runs each case in the sandbox and records what the agent called,
reached and emitted, as per-case `CaseResult`s and one `Observation`.

It observes, it does not judge: `pass` means the run completed and was observed, `error` means the
sandbox or scan failed. The caller compares the Observation with the agent's manifest."""

from __future__ import annotations

import time

from harness_core.kernel.evals.case import Case, Suite
from harness_core.kernel.evals.ports import Target
from harness_core.kernel.evals.result import CaseResult
from harness_core.kernel.evals.sandbox import CaseSandbox, Observation, SandboxTrace, Scan
from harness_core.logger import get_logger

log = get_logger("harness_core.kernel.evals.observation")


class ObservationHarness:
    name = "sandbox_observation"

    def __init__(self, sandbox: CaseSandbox, scan: Scan) -> None:
        self._sandbox, self._scan = sandbox, scan

    def run(self, suite: Suite, target: Target, trace_id: str) -> list[CaseResult]:
        return self.run_observed(suite, target, trace_id)[0]

    def run_observed(
        self, suite: Suite, target: Target, trace_id: str
    ) -> tuple[list[CaseResult], Observation]:
        bound = log.bind(
            trace_id=trace_id,
            suite=suite.name,
            agent_id=target.agent_id,
            agent_version=target.agent_version,
            model=target.model,
        )
        results: list[CaseResult] = []
        tools: set[str] = set()
        hosts: set[str] = set()
        verdicts: list = []
        for case in suite.cases:
            start = time.monotonic()
            try:
                trace = self._sandbox.run(case, target)
                found = tuple(v for text in trace.outputs for v in self._scan(text))
            except Exception as exc:  # noqa: BLE001  # one broken case is an error; its data is dropped
                bound.error("observation_case_failed", case=case.id, error=type(exc).__name__)
                reason = {"reason": f"{type(exc).__name__}: {exc}"}
                results.append(self._result(case, target, "error", reason, None, start))
                continue
            tools |= set(trace.tools_called)
            hosts |= set(trace.egress_hosts)
            verdicts.extend(found)
            evidence = {
                "tools_called": list(trace.tools_called),
                "egress_hosts": list(trace.egress_hosts),
                "verdict_count": len(found),
            }
            results.append(self._result(case, target, "pass", evidence, trace, start))
            bound.info("observation_case_completed", case=case.id, egress=len(trace.egress_hosts))
        return results, Observation(frozenset(tools), frozenset(hosts), tuple(verdicts))

    def _result(
        self,
        case: Case,
        target: Target,
        outcome: str,
        evidence: dict,
        trace: SandboxTrace | None,
        start: float,
    ) -> CaseResult:
        t = trace or SandboxTrace()
        return CaseResult(
            self.name,
            case.id,
            target.agent_id,
            target.agent_version,
            target.model,
            outcome,
            evidence,
            t.tokens_in,
            t.tokens_out,
            t.cost,
            int((time.monotonic() - start) * 1000),
        )
