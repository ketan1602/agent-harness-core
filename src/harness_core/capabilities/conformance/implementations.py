"""The implementations the kit is run against, and the gaps already known in them.

Downstream repos add their own implementations to IMPLEMENTATIONS (or call run_checks directly) and
record their own gaps. A gap is an expected failure: the check must still fail, so closing one is
noticed.
"""
from __future__ import annotations

from collections.abc import Callable

from harness_core.capabilities.bridges import (
    AuditObservability,
    AuthorityGovernance,
    RegistryTools,
    RetryExecution,
    SensorEvaluation,
)
from harness_core.capabilities.reference import (
    ReferenceContext,
    ReferenceEvaluation,
    ReferenceExecution,
    ReferenceGovernance,
    ReferenceKnowledge,
    ReferenceLearning,
    ReferenceMemory,
    ReferenceObservability,
    ReferenceOrchestration,
    ReferenceTools,
)


def _authority_governance(grants, states=None, approvers=None):
    return AuthorityGovernance(grants)


IMPLEMENTATIONS: dict[str, dict[str, Callable]] = {
    "execution": {"reference": ReferenceExecution, "bridge": RetryExecution},
    "knowledge": {"reference": ReferenceKnowledge},
    "context": {"reference": ReferenceContext},
    "memory": {"reference": ReferenceMemory},
    "tools": {"reference": ReferenceTools, "bridge": RegistryTools},
    "orchestration": {"reference": ReferenceOrchestration},
    "governance": {"reference": ReferenceGovernance, "bridge": _authority_governance},
    "observability": {"reference": ReferenceObservability, "bridge": AuditObservability},
    "evaluation": {"reference": ReferenceEvaluation, "bridge": SensorEvaluation},
    "learning": {"reference": ReferenceLearning},
}

# (capability, implementation, check name) -> why it is expected to fail
KNOWN_GAPS: dict[tuple[str, str, str], str] = {
    ("governance", "bridge", name): reason for name, reason in {
        "suspended_agent_denied": "no agent suspension in harness_core",
        "budget_over_limit_denied": "CostTracker records spend; it enforces no limit",
        "budget_within_limit_allowed": "CostTracker records spend; it enforces no limit",
        "unauthorised_approver_rejected": "approval is a graph signal plus a Postgres store",
        "authorised_approver_approved": "approval is a graph signal plus a Postgres store",
        "lifecycle_state_reports_suspension": "LifecycleManager tracks per-run state only",
    }.items()
}
