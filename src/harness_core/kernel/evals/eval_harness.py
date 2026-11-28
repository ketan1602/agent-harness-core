"""Eval harness: runs each case against the agent version on one model, grades with deterministic
checks first and an independent judge for rubrics.

The judge model must differ from the agent's model (an agent never grades itself). A budget
exhausted or a crashed case is an `error`, never a pass."""

from __future__ import annotations

import time

from harness_core.kernel.evals.case import Case, Suite
from harness_core.kernel.evals.checks import failures, steps_of
from harness_core.kernel.evals.ports import Budget, Judge, Reply, Target, Verdict
from harness_core.kernel.evals.result import CaseResult
from harness_core.logger import get_logger

log = get_logger("harness_core.kernel.evals.eval")


class EvalHarness:
    name = "eval"

    def __init__(self, judge: Judge | None, budget: Budget) -> None:
        self._judge, self._budget = judge, budget

    def run(self, suite: Suite, target: Target, trace_id: str) -> list[CaseResult]:
        self._independent(suite, target)
        bound = log.bind(
            trace_id=trace_id,
            suite=suite.name,
            agent_id=target.agent_id,
            agent_version=target.agent_version,
            model=target.model,
        )
        results: list[CaseResult] = []
        spent_tokens, spent_cost = 0, 0.0
        for case in suite.cases:
            if spent_tokens >= self._budget.max_tokens or spent_cost >= self._budget.max_cost:
                result = self._result(case, target, "error", {"reason": "eval budget exhausted"})
            else:
                result = self._run_case(case, target, bound)
            spent_tokens += result.tokens_in + result.tokens_out
            spent_cost += result.cost
            results.append(result)
            bound.info("eval_case_completed", case=case.id, outcome=result.outcome)
        return results

    def _independent(self, suite: Suite, target: Target) -> None:
        if not any("rubric" in c.expect for c in suite.cases):
            return
        if self._judge is None:
            raise ValueError(f"suite '{suite.name}' has rubric cases but no judge is configured")
        if self._judge.model == target.model:
            raise ValueError(
                f"judge model '{self._judge.model}' must differ from the agent's model "
                "(independent grader)"
            )

    def _grade_rubric(self, case: Case, reply: Reply) -> Verdict:
        if self._judge is None:
            raise ValueError("rubric case reached grading without a judge")
        return self._judge.grade(case.expect["rubric"], case, reply)

    def _run_case(self, case: Case, target: Target, bound) -> CaseResult:
        start = time.monotonic()
        try:
            reply = target.agent.respond(case)
            reasons, verdict = failures(case, reply), None
            if "rubric" in case.expect:
                verdict = self._grade_rubric(case, reply)
                reasons += [] if verdict.passed else [f"rubric: {verdict.reason}"]
        except Exception as exc:  # noqa: BLE001  # one broken case must not stop the suite
            bound.error("eval_case_failed", case=case.id, error=type(exc).__name__)
            reason = {"reason": f"{type(exc).__name__}: {exc}"}
            return self._result(case, target, "error", reason, start=start)
        return self._graded(case, target, reply, verdict, reasons, start)

    def _graded(
        self,
        case: Case,
        target: Target,
        reply: Reply,
        verdict: Verdict | None,
        reasons: list[str],
        start: float,
    ) -> CaseResult:
        v_in, v_out, v_cost = (
            (verdict.tokens_in, verdict.tokens_out, verdict.cost) if verdict else (0, 0, 0.0)
        )
        evidence = {
            "reasons": reasons,
            "tool_calls": list(reply.tool_calls),
            "steps": steps_of(reply),
        }
        return self._result(
            case,
            target,
            "fail" if reasons else "pass",
            evidence,
            reply.tokens_in + v_in,
            reply.tokens_out + v_out,
            reply.cost + v_cost,
            start,
        )

    def _result(
        self,
        case: Case,
        target: Target,
        outcome: str,
        evidence: dict,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: float = 0.0,
        start: float | None = None,
    ) -> CaseResult:
        evidence = {**evidence, "known_bad": True} if case.known_bad else evidence
        ms = int((time.monotonic() - start) * 1000) if start is not None else 0
        return CaseResult(
            self.name,
            case.id,
            target.agent_id,
            target.agent_version,
            target.model,
            outcome,
            evidence,
            tokens_in,
            tokens_out,
            cost,
            ms,
        )
