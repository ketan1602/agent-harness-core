"""The series' support agent (the spine) as a kernel loop: its tools, its grants, its approvers.

Grants are the policy allow list. delete_customer is registered (the model can see it and ask for
it) but has no allow rule, so default-deny policy refuses it. Refunds above the limit are
irreversible for that call, so the loop stops at awaiting_approval for a supervisor.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from harness_core.kernel.loop import AgentLoop, Limits, RunResult, build_loop
from harness_core.kernel.protocols import Approvals, Provider, Telemetry
from harness_core.kernel.scenarios.support_tools import (
    AddNote,
    CreateTicket,
    DeleteCustomer,
    IssueRefund,
    LookupOrder,
)
from harness_core.kernel.tools import SchemaTool, ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry
from harness_core.scenarios.support.support import (
    AGENT_ID,
    ALLOWED_CONTEXT,
    APPROVERS,
    SupportBackend,
)

SPINE_ACTOR = AGENT_ID
SUPERVISOR_ID = "supervisor-1"
APPROVER_IDS = frozenset(APPROVERS)
SPINE_GRANTS = ("create_ticket", "add_note", "lookup_order", "issue_refund")

_FACTORIES: dict[str, Callable[[SupportBackend, float], SchemaTool]] = {
    LookupOrder.name: lambda backend, limit: LookupOrder(),
    CreateTicket.name: lambda backend, limit: CreateTicket(backend),
    AddNote.name: lambda backend, limit: AddNote(backend),
    IssueRefund.name: lambda backend, limit: IssueRefund(backend, limit),
    DeleteCustomer.name: lambda backend, limit: DeleteCustomer(backend),
}
SUPPORT_TOOL_NAMES = tuple(_FACTORIES)


def support_registry(
    backend: SupportBackend, refund_limit: float, include: Iterable[str] | None = None
) -> ToolRegistry:
    """Registry of the named support tools (default: all five, including delete_customer)."""
    names = SUPPORT_TOOL_NAMES if include is None else tuple(include)
    unknown = sorted(set(names) - set(_FACTORIES))
    if unknown:
        raise ValueError(f"unknown support tool(s): {', '.join(unknown)}")
    return ToolRegistry(_FACTORIES[name](backend, refund_limit) for name in names)


def build_support_loop(
    provider: Provider,
    backend: SupportBackend,
    *,
    refund_limit: float,
    telemetry: Telemetry | None = None,
    approvals: Approvals | None = None,
    limits: Limits | None = None,
    **kw: Any,
) -> AgentLoop:
    """build_loop with the spine's grants as the allow list and no rule for delete_customer."""
    loop = build_loop(
        provider,
        support_registry(backend, refund_limit),
        telemetry or InMemoryTelemetry(),
        allow=SPINE_GRANTS,
        approvals=approvals,
        limits=limits,
        **kw,
    )
    loop.support_backend = backend  # lets run_utterance report the backend's recorded effects
    return loop


def _task(utterance: str, context: Mapping[str, Any] | None) -> str:
    if not context:
        return utterance
    refused = sorted(set(context) - ALLOWED_CONTEXT)
    if refused:
        raise ValueError(f"context fields not allowed: {', '.join(refused)}")
    return f"{utterance}\n\nContext: {json.dumps(dict(context), sort_keys=True)}"


def run_utterance(
    loop: AgentLoop,
    utterance: str,
    context: Mapping[str, Any] | None = None,
    *,
    backend: SupportBackend | None = None,
) -> dict[str, Any]:
    """Run one request. Returns status, stop reason, tools called, the backend's effects, and the
    RunResult (for `loop.resume` after an approval). The backend defaults to the one that
    `build_support_loop` attached."""
    backend = backend or getattr(loop, "support_backend", None)
    if backend is None:
        raise ValueError("run_utterance needs a backend (build the loop with build_support_loop)")
    res: RunResult = loop.run(_task(utterance, context), actor=SPINE_ACTOR)
    return {
        "status": res.status,
        "stop_reason": res.stop_reason,
        "tools_called": list(res.tools_called),
        "effects": list(backend.effects),
        "approval_request_id": res.approval_request_id,
        "run_id": res.run_id,
        "result": res,
    }
