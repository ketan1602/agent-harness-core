"""
agent-harness-core — Foundation harness layer for the Beyond the Model series.

Public API:
    AgentHarness            — wraps any LangGraph graph with operational capabilities
    HarnessResult           — result dataclass returned by AgentHarness.run()
    HarnessConfig           — configuration dataclass
    LifecycleManager        — manages agent state transitions
    AgentLifecycleState     — enum of valid lifecycle states
    RetryPolicy             — configurable retry and backoff
    with_retry              — async retry decorator
    ContractValidator       — validates input/output against Pydantic schemas
    ContractViolationError  — raised on schema validation failure
    AuditEmitter            — structured audit log emitter
    CostTracker             — per-run token cost tracker
    get_logger              — returns a bound structlog logger
    load_config             — loads harness config from YAML
    StoreBundle             — typed container of all backing-store adapters
    build_stores            — builds StoreBundle from env vars (config-driven)
    HealthChecker           — liveness + readiness probes for all stores
"""

from harness_core._store_factory import StoreBundle, build_stores
from harness_core.audit import AuditEmitter
from harness_core.authority import AuthorityViolationError, DecisionAuthority, authority_guard
from harness_core.config import load_config
from harness_core.contract_spec import AgentContract
from harness_core.contracts import ContractValidator, ContractViolationError
from harness_core.cost import CostTracker
from harness_core.failure_classifier import FailureCategory, FailureClassifier, FailureReport
from harness_core.harness import AgentHarness
from harness_core.health import HealthChecker
from harness_core.lifecycle import AgentLifecycleState, LifecycleManager
from harness_core.logger import get_logger
from harness_core.retry import RetryPolicy, with_retry
from harness_core.schemas import HarnessConfig, HarnessResult
from harness_core.sensors import SensorResult, SensorRunner
from harness_core.signals import ApprovalRequiredSignal
from harness_core.tools import ToolRegistry, ToolSpec

__version__ = "3.0.0"

__all__ = [
    "AgentContract",
    "AgentHarness",
    "AgentLifecycleState",
    "ApprovalRequiredSignal",
    "AuditEmitter",
    "AuthorityViolationError",
    "ContractValidator",
    "ContractViolationError",
    "CostTracker",
    "DecisionAuthority",
    "FailureCategory",
    "FailureClassifier",
    "FailureReport",
    "HarnessConfig",
    "HarnessResult",
    "HealthChecker",
    "LifecycleManager",
    "RetryPolicy",
    "SensorResult",
    "SensorRunner",
    "StoreBundle",
    "ToolRegistry",
    "ToolSpec",
    "authority_guard",
    "build_stores",
    "get_logger",
    "load_config",
    "with_retry",
]
