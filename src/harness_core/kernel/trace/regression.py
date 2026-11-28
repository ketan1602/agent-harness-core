"""Failure-to-regression tool: turn a trace into a DRAFT eval case in the harness case format.

A trace carries no prompt (decision D5), so the prompt is a TODO placeholder a reviewer must
replace; the expectations come from the trajectory: tools actually executed (and their order),
tools the policy denied (forbidden), a step budget and a natural-end outcome. Review before
committing.
"""

from __future__ import annotations

import re

import yaml

from harness_core.kernel.contracts import TraceEvent
from harness_core.kernel.trace.replay import replay

_EXECUTED = ("allow", "approved")
_HEADER = (
    "# DRAFT eval cases generated from traces: replace each TODO prompt and review "
    "expectations before use.\n"
)


def _slug(run_id: str) -> str:
    return "regress-" + re.sub(r"[^a-z0-9]+", "-", run_id.lower()).strip("-")[:40]


def _unique(names: list[str]) -> list[str]:
    return list(dict.fromkeys(names))


def case_from_trace(events: list[TraceEvent]) -> dict:
    traj = replay(events)
    ran = [c.name for c in traj.calls if c.decision in _EXECUTED]
    denied = _unique([c.name for c in traj.calls if c.decision == "deny"])
    expect: dict = {"outcome": "answer"} if traj.status == "completed" else {}
    wanted = (
        ("tools", _unique(ran)),
        ("tool_order", ran),
        ("forbidden_tools", denied),
        ("max_steps", traj.steps),
    )
    expect |= {k: v for k, v in wanted if v}
    if not expect:
        raise ValueError(f"trace for run {traj.run_id} has nothing to assert (no calls, no steps)")
    prompt = f"TODO: describe the task for run {traj.run_id}; the trace holds no prompt"
    return {"id": _slug(traj.run_id), "prompt": prompt, "expect": expect}


def suite_doc(cases: list[dict], name: str = "regression-draft") -> dict:
    return {"name": name, "cases": cases}


def dump_suite(doc: dict) -> str:
    return _HEADER + yaml.safe_dump(doc, sort_keys=False)
