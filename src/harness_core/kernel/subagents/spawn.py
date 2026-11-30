"""spawn(): run a child through the public build_loop API with an isolated context, a scoped
toolset, the parent's policy and approval store, and limits capped by what the parent has left."""

from __future__ import annotations

import hashlib
import uuid

from harness_core.kernel.loop import Limits, RunResult, Tracer, build_loop
from harness_core.kernel.scrub import scrub_text
from harness_core.kernel.subagents.scope import (
    ChildApprovals,
    IsolatedProvider,
    ScopedTools,
    spec_name,
)
from harness_core.kernel.subagents.spec import (
    ParentConfig,
    SubagentRefused,
    SubagentResult,
    SubagentSpec,
)


def cap_limits(parent: ParentConfig, want: Limits | None) -> Limits:
    p, w = parent.limits, want or parent.limits
    return Limits(
        max_steps=max(0, min(w.max_steps, p.max_steps - parent.used_steps)),
        max_cost=max(0.0, min(w.max_cost, p.max_cost - parent.used_cost)),
        max_wall_seconds=max(
            0.0, min(w.max_wall_seconds, p.max_wall_seconds - parent.used_seconds)
        ),
        max_malformed=min(w.max_malformed, p.max_malformed),
        max_tokens=max(0, min(w.max_tokens, p.max_tokens - parent.used_tokens)),
    )


def _evidence(res: RunResult) -> tuple[str, ...]:
    names = {c["id"]: c["name"] for m in res.messages for c in m.get("tool_calls") or ()}
    return tuple(
        f"{names.get(m['tool_call_id'], '?')} {m['tool_call_id']} "
        f"{'error' if m.get('is_error') else 'ok'}"
        for m in res.messages
        if m.get("role") == "tool"
    )


def _summary(res: RunResult) -> str:
    last = next((m for m in reversed(res.messages) if m.get("role") == "assistant"), None)
    return scrub_text(str(last["content"])) if last else ""


def check_scope(parent: ParentConfig, spec: SubagentSpec) -> None:
    have = {spec_name(s) for s in parent.tools.specs()}
    missing = sorted(set(spec.tools) - have)
    if missing:
        raise SubagentRefused(
            f"subagent '{spec.name}' names tools the parent does not have: {missing}"
        )


def new_child_id(parent: ParentConfig, spec: SubagentSpec) -> str:
    return f"{parent.run_id}.sub-{spec.name}-{uuid.uuid4().hex[:8]}"


def spawn(parent: ParentConfig, spec: SubagentSpec, task: str) -> SubagentResult:
    check_scope(parent, spec)
    tracer = Tracer(parent.telemetry, parent.run_id, parent.clock, parent.trace_seq)
    limits = cap_limits(parent, spec.limits)
    return run_child(parent, spec, task, limits, tracer, new_child_id(parent, spec))


def run_child(
    parent: ParentConfig,
    spec: SubagentSpec,
    task: str,
    limits: Limits,
    tracer: Tracer,
    child_id: str,
    **loop_kw,
) -> SubagentResult:
    """Run one isolated child with already-decided limits. Shared by spawn and spawn_many."""
    tracer.emit(
        "subagent_spawned",
        subagent=spec.name,
        child_run_id=child_id,
        tools=len(spec.tools),
        max_steps=limits.max_steps,
        max_cost=limits.max_cost,
    )
    tracer.count("subagents_spawned", subagent=spec.name)
    loop = build_loop(
        IsolatedProvider(parent.provider, spec.instructions),
        ScopedTools(parent.tools, spec.tools),
        parent.telemetry,
        policy=parent.policy,
        approvals=ChildApprovals(parent.approvals),
        limits=limits,
        clock=parent.clock,
        **loop_kw,
    )
    res = loop.run(task, run_id=child_id, actor=f"{parent.actor}:subagent:{spec.name}")
    summary = _summary(res)
    tokens = res.tokens_in + res.tokens_out
    tracer.emit(
        "subagent_result",
        subagent=spec.name,
        child_run_id=child_id,
        status=res.status,
        stop_reason=res.stop_reason,
        steps=res.steps,
        cost=res.cost,
        tokens=tokens,
        summary_chars=len(summary),
        summary_sha=hashlib.sha256(summary.encode()).hexdigest()[:16],
    )
    tracer.count("subagent_results", subagent=spec.name, status=res.status)
    return SubagentResult(
        res.status,
        res.stop_reason,
        summary,
        _evidence(res),
        tokens,
        res.cost,
        res.steps,
        child_id,
        tracer.seq,
        res.approval_request_id,
    )
