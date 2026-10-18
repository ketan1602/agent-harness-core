"""Every capability implementation, run through the conformance kit."""
from __future__ import annotations

import pytest

from harness_core.capabilities import contracts
from harness_core.capabilities.bridges import (
    AuditObservability,
    AuthorityGovernance,
    RegistryTools,
    RetryExecution,
    SensorEvaluation,
)
from harness_core.capabilities.conformance import CHECKS, checks_for, run_check, run_checks
from harness_core.capabilities.model import CAPABILITIES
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


IMPLEMENTATIONS = {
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

KNOWN_GAPS = {
    ("governance", "bridge", name): reason for name, reason in {
        "suspended_agent_denied": "no agent suspension in harness_core",
        "budget_over_limit_denied": "CostTracker records spend; it enforces no limit",
        "budget_within_limit_allowed": "CostTracker records spend; it enforces no limit",
        "unauthorised_approver_rejected": "approval is a graph signal plus a Postgres store",
        "authorised_approver_approved": "approval is a graph signal plus a Postgres store",
        "lifecycle_state_reports_suspension": "LifecycleManager tracks per-run state only",
    }.items()
}


def _cases():
    for capability, impls in IMPLEMENTATIONS.items():
        for impl, factory in impls.items():
            for item in checks_for(capability):
                gap = KNOWN_GAPS.get((capability, impl, item.name))
                marks = [pytest.mark.xfail(strict=True, reason=gap)] if gap else []
                yield pytest.param(item, factory, id=f"{capability}-{impl}-{item.name}", marks=marks)


@pytest.mark.parametrize(("item", "factory"), list(_cases()))
async def test_implementation_conforms(item, factory):
    result = await run_check(item, factory)
    assert result.passed, result.error


def test_every_capability_has_checks_and_a_reference_implementation():
    for capability in CAPABILITIES:
        assert checks_for(capability.key), capability.key
        assert "reference" in IMPLEMENTATIONS[capability.key], capability.key


def test_implementations_satisfy_their_contracts():
    protocols = {"execution": contracts.ExecutionHarness, "tools": contracts.ToolHarness,
                 "governance": contracts.PolicyGovernanceHarness,
                 "observability": contracts.ObservabilityHarness,
                 "evaluation": contracts.EvaluationHarness}
    assert isinstance(ReferenceTools({}), protocols["tools"])
    assert isinstance(RegistryTools({}), protocols["tools"])
    assert isinstance(AuthorityGovernance({}), protocols["governance"])
    assert isinstance(AuditObservability(), protocols["observability"])
    assert isinstance(SensorEvaluation(), protocols["evaluation"])
    assert isinstance(RetryExecution(lambda r: r), protocols["execution"])


class _FailOpenTools(ReferenceTools):
    """A broken implementation: an identity with no grants may call anything."""

    async def check(self, tool, arguments, identity):
        if identity not in self._grants:
            return {"allowed": True, "reason": "allowed"}
        return await super().check(tool, arguments, identity)


async def test_the_kit_catches_a_broken_implementation():
    results = await run_checks("tools", _FailOpenTools)
    failed = {r.name for r in results if not r.passed}
    assert failed == {"ungranted_identity_rejected", "check_rejects_an_ungranted_identity"}


def test_the_registry_holds_every_check_once():
    names = [(c.capability, c.name) for c in CHECKS]
    assert len(names) == len(set(names)) and len(names) > 50
