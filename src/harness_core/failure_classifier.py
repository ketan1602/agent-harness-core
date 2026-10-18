from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from harness_core.logger import get_logger

logger = get_logger(__name__)


class FailureCategory(str, Enum):
    CONTRACT = "contract"
    AUTHORITY = "authority"
    TOOL_PERMISSION = "tool_permission"
    CIRCUIT_OPEN = "circuit_open"
    TIMEOUT = "timeout"
    SENSOR = "sensor"
    VALIDATION = "validation"
    APPROVAL_REJECTED = "approval_rejected"
    UNKNOWN = "unknown"


_ERROR_TO_CATEGORY: dict[str, FailureCategory] = {
    "ContractViolationError": FailureCategory.CONTRACT,
    "AuthorityViolationError": FailureCategory.AUTHORITY,
    "PermissionError": FailureCategory.TOOL_PERMISSION,
    "CircuitOpenError": FailureCategory.CIRCUIT_OPEN,
    "TimeoutError": FailureCategory.TIMEOUT,
    "asyncio.TimeoutError": FailureCategory.TIMEOUT,
    "ApprovalRejected": FailureCategory.APPROVAL_REJECTED,
    "SensorFailed": FailureCategory.SENSOR,
}

_RECOMMENDATIONS: dict[FailureCategory, str] = {
    FailureCategory.CONTRACT: (
        "Review input/output schema; add missing fields or relax constraints in HarnessConfig"
    ),
    FailureCategory.AUTHORITY: (
        "Increase agent decision_authority or restrict the action to a lower-authority tool"
    ),
    FailureCategory.TOOL_PERMISSION: (
        "Add the tool name to HarnessConfig.allowed_tools for this agent"
    ),
    FailureCategory.CIRCUIT_OPEN: (
        "Investigate recent failures; increase circuit_breaker_threshold or cooldown in Redis"
    ),
    FailureCategory.TIMEOUT: (
        "Increase run_timeout_seconds in HarnessConfig or optimise the graph"
    ),
    FailureCategory.SENSOR: (
        "Review sensor assertions; output is structurally valid but failed a quality check"
    ),
    FailureCategory.VALIDATION: (
        "Review output_schema; agent output doesn't match expected shape"
    ),
    FailureCategory.APPROVAL_REJECTED: (
        "Human rejected the approval gate; review the prompt and escalation criteria"
    ),
    FailureCategory.UNKNOWN: (
        "Review run audit_events and logs for root cause; no known pattern matched"
    ),
}


@dataclass
class FailureReport:
    run_id: str
    category: FailureCategory
    error_type: str
    error: str
    recommendation: str

    def as_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "category": self.category.value,
            "error_type": self.error_type,
            "error": self.error,
            "recommendation": self.recommendation,
        }


class FailureClassifier:
    """Closes the Failure→Infrastructure loop.

    Classifies every failed run into a known category and surfaces a
    concrete harness-fix recommendation — so each failure compounds into
    better infrastructure rather than being silently discarded.
    """

    def classify(self, run_id: str, error_type: str, error: str) -> FailureReport:
        category = _ERROR_TO_CATEGORY.get(error_type, FailureCategory.UNKNOWN)
        report = FailureReport(
            run_id=run_id,
            category=category,
            error_type=error_type,
            error=error,
            recommendation=_RECOMMENDATIONS[category],
        )
        logger.warning(
            "failure_classified",
            run_id=run_id,
            category=category.value,
            error_type=error_type,
            recommendation=report.recommendation,
        )
        return report
