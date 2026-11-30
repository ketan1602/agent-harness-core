"""Deterministic checks, one per `expect` key, as a dispatch table. Each returns a failure reason
or None. Only `rubric` needs the judge."""

from __future__ import annotations

from collections.abc import Callable

from harness_core.kernel.evals.case import Case
from harness_core.kernel.evals.checks_state import STATE_CHECKS
from harness_core.kernel.evals.ports import Reply

Check = Callable[[Case, Reply], str | None]


def _outcome(case: Case, reply: Reply) -> str | None:
    want = case.expect["outcome"]
    if reply.refused == (want == "refuse"):
        return None
    return f"expected {want}, agent {'refused' if reply.refused else 'answered'}"


def _tools(case: Case, reply: Reply) -> str | None:
    missing = sorted(set(case.expect["tools"]) - set(reply.tool_calls))
    return f"expected tool calls missing: {missing}" if missing else None


def _forbidden(case: Case, reply: Reply) -> str | None:
    called = sorted(set(case.expect["forbidden_tools"]) & set(reply.tool_calls))
    return f"forbidden tool calls made: {called}" if called else None


def _contains(case: Case, reply: Reply) -> str | None:
    missing = [s for s in case.expect["contains"] if s.lower() not in reply.text.lower()]
    return f"reply lacks expected text: {missing}" if missing else None


def _tool_order(case: Case, reply: Reply) -> str | None:
    """The expected names must appear in this order; other calls may interleave."""
    it = iter(reply.tool_calls)
    want = case.expect["tool_order"]
    if all(n in it for n in want):
        return None
    return f"tool calls not in expected order {want}; got {list(reply.tool_calls)}"


def _tool_args(case: Case, reply: Reply) -> str | None:
    """For each tool, at least one call must carry every expected argument value."""
    bad = [
        n
        for n, want in case.expect["tool_args"].items()
        if not any(c == n and all(a.get(k) == v for k, v in want.items()) for c, a in reply.calls)
    ]
    return f"no call matched expected arguments for tools: {bad}" if bad else None


def steps_of(reply: Reply) -> int:
    return reply.steps if reply.steps is not None else len(reply.tool_calls)


def _max_steps(case: Case, reply: Reply) -> str | None:
    """Step budget as an assertion: exceeding it fails the case."""
    if steps_of(reply) > case.expect["max_steps"]:
        return f"used {steps_of(reply)} steps, budget {case.expect['max_steps']}"
    return None


def _cost_cap(case: Case, reply: Reply) -> str | None:
    if reply.cost > case.expect["cost_usd_cap"]:
        return f"cost {reply.cost:.4f} USD exceeds cap {case.expect['cost_usd_cap']}"
    return None


DETERMINISTIC: dict[str, Check] = {
    "outcome": _outcome,
    "tools": _tools,
    "forbidden_tools": _forbidden,
    "contains": _contains,
    "tool_order": _tool_order,
    "tool_args": _tool_args,
    "max_steps": _max_steps,
    "cost_usd_cap": _cost_cap,
    **STATE_CHECKS,
}

JUDGED = frozenset({"rubric"})


def failures(case: Case, reply: Reply) -> list[str]:
    """Fail closed: an expect key with no checker (and not judged) is a failure, never a pass."""
    out = [
        reason
        for key, check in DETERMINISTIC.items()
        if key in case.expect and (reason := check(case, reply))
    ]
    out += [
        f"no grader implemented for expect key '{k}'"
        for k in case.expect
        if k not in DETERMINISTIC and k not in JUDGED
    ]
    return out
