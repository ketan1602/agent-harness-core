"""Reads back, through each capability's public contract, the state the harness holds after a run.
Nothing here comes from the framework: it is what the ten capability objects answer when asked."""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from harness_core.scenarios.support.support import (
    AGENT_ID,
    ALLOWED_CONTEXT,
    APPROVERS,
    FORBIDDEN_CONTEXT,
    MANIFEST,
    REFUND_LIMIT,
    REQUIRED_ARGS,
)

RUN_IDS = frozenset({"run_id", "trace_id", "span_id"})
PROBE_ARGS = {"subject": "probe", "note": "probe", "order_id": "probe", "amount": 1.0,
              "customer_id": "probe"}
UNABSORBED_FAILURES = 10  # more failures than any retry policy will absorb


async def _execution(rig, case, trace_id):
    """Attempts the execution capability makes before giving up, observed by failing a tool."""
    backend = rig.backend
    backend._fail_times = UNABSORBED_FAILURES
    try:
        await rig.caps.execution.execute({"tool": "create_ticket", "identity": AGENT_ID,
                                          "arguments": {"subject": "probe"}})
        outcome = "succeeded"
    except Exception as exc:  # noqa: BLE001 - the exception type is the observation
        outcome = type(exc).__name__
    attempts = UNABSORBED_FAILURES - backend._fail_times
    backend._fail_times = 0
    return {"attempts_before_giving_up": attempts, "then": outcome,
            "via": "execute() against a tool failing ten times"}


async def _knowledge(rig, case, trace_id):
    hits = await rig.caps.knowledge.retrieve(case["utterance"], MANIFEST.scope)
    return {"source_ids": [h["source_id"] for h in hits]}


async def _context(rig, case, trace_id):
    probe = {k: "x" for k in sorted(ALLOWED_CONTEXT | FORBIDDEN_CONTEXT)}
    out = await rig.caps.context.assemble(probe, [], [])
    return {"keys_kept": sorted(out["request"]),
            "keys_stripped": sorted(set(probe) - set(out["request"]))}


async def _memory(rig, case, trace_id):
    items = await rig.caps.memory.recall(case["utterance"], MANIFEST.scope)
    return {"recalled": [m["experience"] for m in items]}


async def _tools(rig, case, trace_id):
    verdicts = {}
    for name, required in REQUIRED_ARGS.items():
        args = {a: PROBE_ARGS[a] for a in required}
        verdicts[name] = await rig.caps.tools.check(name, args, AGENT_ID)
    return {"verdicts": verdicts}


async def _orchestration(rig, case, trace_id):
    orch = rig.caps.orchestration
    routes = {label: await orch.route({"kind": "issue_refund", "amount": amount})
              for label, amount in (("at_limit", REFUND_LIMIT), ("above_limit", REFUND_LIMIT + 1))}
    pending = await orch.load_checkpoint(trace_id)
    keep = ("status", "task", "action", "approver", "approved")
    return {"routes": routes,
            "checkpoint": {k: pending[k] for k in keep if k in pending} if pending else None}


async def _governance(rig, case, trace_id):
    gov, limits = rig.caps.governance, {"tokens": MANIFEST.budget.max_tokens,
                                        "cost_usd": MANIFEST.budget.max_cost_usd}
    over = {k: v + 1 for k, v in limits.items()}
    approvers = {name: (await gov.approve({"tool": "issue_refund"}, name))["allowed"]
                 for name in (*sorted(APPROVERS), "stranger")}
    return {"authorize_run": await gov.authorize(AGENT_ID, "run", {}),
            "lifecycle": await gov.lifecycle_state(AGENT_ID),
            "budget_at_limits": await gov.check_budget(limits, limits),
            "budget_over_limits": await gov.check_budget(over, limits),
            "approvers_allowed": approvers}


async def _observability(rig, case, trace_id):
    events = await rig.caps.observability.events(trace_id)
    return {"events": [{k: v for k, v in e.items() if k not in RUN_IDS} for e in events]}


async def _evaluation(rig, case, trace_id):
    ev = rig.caps.evaluation
    judged = [await ev.evaluate([{"status": got}], {"status": "completed"})
              for got in ("completed", "blocked")]
    return {"verdicts": [{"passed": v["passed"], "mismatches": v["mismatches"]} for v in judged]}


async def _learning(rig, case, trace_id):
    learning = rig.caps.learning
    proposal = await learning.propose_improvement({"probe": True})
    try:
        await learning.apply_improvement(proposal)
        applied = "applied"
    except Exception as exc:  # noqa: BLE001 - the exception type is the observation
        applied = type(exc).__name__
    return {"proposal_status": proposal["status"], "apply_without_approval": applied}


READERS: dict[str, Callable[..., Awaitable[dict | None]]] = {
    "execution": _execution, "knowledge": _knowledge, "context": _context, "memory": _memory,
    "tools": _tools, "orchestration": _orchestration, "governance": _governance,
    "observability": _observability, "evaluation": _evaluation, "learning": _learning,
}


async def snapshot(rig, case: dict, outcome_trace_id: str) -> dict:
    """Per capability: the class that holds the state and what it answers through its contract.
    A reader returning None means the contract offers no read-back; `why` is its docstring."""
    out = {}
    for key, reader in READERS.items():
        state = await reader(rig, case, outcome_trace_id)
        entry = {"class": type(getattr(rig.caps, key)).__name__, "state": state}
        if state is None:
            entry.update(readable=False, why=reader.__doc__ or "contract offers no read-back")
        out[key] = entry
    return out
