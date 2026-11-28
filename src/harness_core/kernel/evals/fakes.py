"""Scripted stand-ins for the agent, judge, result sink and sandbox. Test doubles for tests and
dry runs of the harness; they produce no measurements."""

from __future__ import annotations

from harness_core.kernel.evals.case import Case
from harness_core.kernel.evals.ports import Reply, Target, Verdict
from harness_core.kernel.evals.result import CaseResult
from harness_core.kernel.evals.sandbox import SandboxTrace


class FakeAgent:
    """Replies by case id from a script; an exception in the script is raised (a crashing agent)."""

    def __init__(self, script: dict[str, Reply | Exception]) -> None:
        self._script = script
        self.seen: list[str] = []

    def respond(self, case: Case) -> Reply:
        self.seen.append(case.id)
        reply = self._script[case.id]
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeJudge:
    def __init__(self, model: str = "judge-model", passed: bool = True, reason: str = "") -> None:
        self.model, self._verdict = model, Verdict(passed, reason, 5, 2, 0.001)
        self.calls: list[tuple[str, str]] = []

    def grade(self, rubric: str, case: Case, reply: Reply) -> Verdict:
        self.calls.append((rubric, case.id))
        return self._verdict


class FakeCatalog:
    def __init__(self, fail: bool = False) -> None:
        self.recorded: list[CaseResult] = []
        self._fail = fail

    def record_eval_result(self, result: CaseResult) -> None:
        if self._fail:
            raise ConnectionError("catalog unavailable")
        self.recorded.append(result)


class FakeSandbox:
    """Scripted sandbox (no container, no network): returns a trace by case id.

    An exception in the script simulates a sandbox failure."""

    def __init__(self, script: dict) -> None:
        self._script = script

    def run(self, case: Case, target: Target) -> SandboxTrace:
        trace = self._script[case.id]
        if isinstance(trace, Exception):
            raise trace
        return trace
