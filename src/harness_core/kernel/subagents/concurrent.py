"""spawn_many(): run several children at once on threads, with the same isolation as spawn().

Safety under concurrency:
* Budget slices are reserved from one BudgetLedger, in spec order, before any thread starts, so the
  children's combined budget never exceeds the parent's remainder. A spec without limits asks for an
  equal share of what is left; one with limits asks for those (shrunk if they do not fit). A child
  whose slice cannot be given at all (nothing left) is not run and comes back with status "refused".
* Every child still gets IsolatedProvider, ScopedTools and ChildApprovals; the shared approvals
  store and telemetry are wrapped in locks, so a grant is consumed by exactly one caller.
* A child that raises comes back with status "failed" and the exception TYPE only; siblings finish.
* Results are returned in the order of `specs`, whatever order the children finish in.
The provider and the tools are shared between children and are called concurrently: they must be
thread-safe, or pass serialize_provider=True to take one model call at a time.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from harness_core.kernel.subagents.ledger import BudgetLedger, Reservation, Usage
from harness_core.kernel.subagents.locked import (
    LockedApprovals,
    LockedProvider,
    LockedTelemetry,
    LockedTracer,
)
from harness_core.kernel.subagents.spawn import check_scope, new_child_id, run_child
from harness_core.kernel.subagents.spec import (
    ParentConfig,
    SubagentRefused,
    SubagentResult,
    SubagentSpec,
)
from harness_core.logger import get_logger

log = get_logger("harness_core.kernel.subagents.concurrent")

WORKERS_ENV = "HARNESS_SUBAGENT_WORKERS"
DEFAULT_WORKERS = 4
FAILED = "failed"  # status of a child that raised; stop_reason is the exception type name
REFUSED = "refused"  # status of a child that got no budget; stop_reason is "budget"

Job = tuple[SubagentSpec, str]  # (spec, task)


def resolve_workers(max_workers: int | None, count: int) -> int:
    if max_workers is None:
        raw = os.environ.get(WORKERS_ENV)
        if raw is None:
            return min(DEFAULT_WORKERS, count)
        source = WORKERS_ENV
        try:
            value = int(raw)
        except ValueError:
            raise ValueError(f"{WORKERS_ENV} must be a positive integer") from None
    else:
        source, value = "max_workers", max_workers
    if value < 1:
        raise ValueError(f"{source} must be a positive integer")
    return min(value, count)


def _shared_view(parent, provider, tools, policy, telemetry, approvals, serialize):
    """The parent as the children see it: the shared collaborators wrapped in locks."""
    inner = provider or parent.provider
    return replace(
        parent,
        provider=LockedProvider(inner) if serialize else inner,
        tools=tools or parent.tools,
        policy=policy or parent.policy,
        telemetry=LockedTelemetry(telemetry or parent.telemetry),
        approvals=LockedApprovals(approvals or parent.approvals),
    )


def _outcome(status, reason, child_id, tracer) -> SubagentResult:
    return SubagentResult(status, reason, "", (), 0, 0.0, 0, child_id, tracer.seq)


def _refuse(spec, ledger, want, tracer, child_id) -> Reservation | SubagentResult:
    try:
        return ledger.reserve(want)
    except SubagentRefused:
        tracer.emit("subagent_refused", subagent=spec.name, child_run_id=child_id, reason="budget")
        tracer.count("subagent_refused", subagent=spec.name)
        return _outcome(REFUSED, "budget", child_id, tracer)


def _failed(spec, exc, child_id, tracer) -> SubagentResult:
    kind = type(exc).__name__
    log.warning("subagent_failed", subagent=spec.name, child_run_id=child_id, error_type=kind)
    tracer.emit("subagent_failed", subagent=spec.name, child_run_id=child_id, error_type=kind)
    tracer.count("subagent_failures", subagent=spec.name, error_type=kind)
    return _outcome(FAILED, kind, child_id, tracer)


def _run_slot(view, job, reservation, tracer, child_id, ledger, loop_kw) -> SubagentResult:
    spec, task = job
    usage, start = None, view.clock()  # unknown consumption returns nothing to the pool
    try:
        res = run_child(view, spec, task, reservation.limits, tracer, child_id, **loop_kw)
        usage = Usage(res.steps, res.cost, res.tokens, max(0.0, view.clock() - start))
        return res
    except Exception as exc:  # noqa: BLE001 - isolation boundary: logged, type-only result
        return _failed(spec, exc, child_id, tracer)
    finally:
        ledger.release(reservation, usage)


def spawn_many(
    parent: ParentConfig,
    specs: Sequence[Job],
    provider=None,
    tools=None,
    policy=None,
    telemetry=None,
    approvals=None,
    *,
    max_workers: int | None = None,
    ledger: BudgetLedger | None = None,
    serialize_provider: bool = False,
    **kw,
) -> list[SubagentResult]:
    """Run each (spec, task) as a child; the optional collaborators override the parent's own.
    Raises SubagentRefused before anything starts if a spec names a tool the parent lacks."""
    jobs = list(specs)
    workers = resolve_workers(max_workers, max(len(jobs), 1))
    if not jobs:
        return []
    view = _shared_view(parent, provider, tools, policy, telemetry, approvals, serialize_provider)
    for spec, _ in jobs:
        check_scope(view, spec)
    ledger = ledger or BudgetLedger(parent)
    tracer = LockedTracer(view.telemetry, parent.run_id, parent.clock, parent.trace_seq)
    ids = [new_child_id(parent, spec) for spec, _ in jobs]
    default = ledger.share(len(jobs))  # a spec without limits asks for an equal share
    slices = [
        _refuse(spec, ledger, spec.limits or default, tracer, cid)
        for (spec, _), cid in zip(jobs, ids)
    ]
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="subagent") as pool:
        futures = [
            s
            if isinstance(s, SubagentResult)
            else pool.submit(_run_slot, view, job, s, tracer, cid, ledger, kw)
            for job, s, cid in zip(jobs, slices, ids)
        ]
        return [f if isinstance(f, SubagentResult) else f.result() for f in futures]
