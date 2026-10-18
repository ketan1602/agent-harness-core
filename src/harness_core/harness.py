from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel

from harness_core._run_executor import _RunCtx, execute_run
from harness_core._store_factory import StoreBundle, build_stores
from harness_core.authority import DecisionAuthority
from harness_core.config import load_config
from harness_core.contract_spec import AgentContract
from harness_core.contracts import ContractValidator
from harness_core.evaluator import GoalEvaluatorBase, NullGoalEvaluator
from harness_core.logger import get_logger
from harness_core.retry import RetryPolicy
from harness_core.schemas import HarnessConfig, HarnessResult
from harness_core.sensors import SensorRunner

logger = get_logger(__name__)


class AgentHarness:
    """Wraps any LangGraph compiled graph with full operational capabilities.

    Lifecycle, retry, I/O contract validation, audit, cost tracking,
    circuit breaker, checkpoint/resume, sensors, tool authority,
    human gates, and failure classification — all config-driven.

    Usage:
        harness = AgentHarness(graph=my_graph, agent_name="my-agent",
                               agent_version="1.0.0",
                               input_schema=MyInput, output_schema=MyOutput)
        result = await harness.run({"field": "value"})
    """

    def __init__(
        self,
        graph: Any,
        agent_name: str,
        agent_version: str,
        input_schema: type[BaseModel],
        output_schema: type[BaseModel],
        config: HarnessConfig | None = None,
        config_path: str = "config/harness.yaml",
        stores: StoreBundle | None = None,
        contract: AgentContract | None = None,
        sensors: SensorRunner | None = None,
        tool_registry: Any | None = None,
        evaluator: GoalEvaluatorBase | None = None,
    ) -> None:
        self._config = config or load_config(config_path)
        authority = DecisionAuthority(self._config.authority)
        self._stores = stores if stores is not None else build_stores()
        self._ctx = _RunCtx(
            graph=graph,
            agent_name=agent_name,
            agent_version=agent_version,
            config=self._config,
            retry_policy=RetryPolicy(self._config),
            validator=ContractValidator(input_schema, output_schema),
            stores=self._stores,
            sensors=sensors or SensorRunner(),
            contract=contract,
            authority=authority,
            tool_registry=tool_registry,
            evaluator=evaluator or NullGoalEvaluator(),
        )
        self._run_count = 0
        self._failure_count = 0

    async def run(self, input_data: dict, run_id: str | None = None) -> HarnessResult:
        """Execute the graph. Never raises — always returns HarnessResult.

        Pass run_id to resume a previously checkpointed run after a crash.
        """
        rid = run_id or str(uuid.uuid4())
        result = await execute_run(self._ctx, input_data, rid)
        if result.success:
            self._run_count += 1
        elif not result.awaiting_approval:
            self._failure_count += 1
        return result

    async def resume(self, run_id: str, gate_id: str) -> HarnessResult:
        """Resume a run paused at a human gate.

        Checks the ApprovalStore for the gate decision.  If approved, re-runs
        from the stored checkpoint.  If rejected or still pending, returns a
        failed HarnessResult immediately.
        """
        record = await self._stores.approval.get(gate_id)
        if record is None:
            return _gate_error(run_id, gate_id, "GateNotFound", "Approval gate not found")
        if record.status == "pending":
            return _gate_error(run_id, gate_id, "PendingApproval", "Still awaiting approval",
                               awaiting=True)
        if record.status == "rejected":
            return _gate_error(run_id, gate_id, "ApprovalRejected", "Approval was rejected")
        checkpoint = await self._stores.checkpoint.load(run_id)
        input_data = checkpoint.state if checkpoint else {}
        return await self.run(input_data, run_id=run_id)

    @property
    def stores(self) -> StoreBundle:
        return self._stores

    @property
    def run_count(self) -> int:
        return self._run_count

    @property
    def failure_count(self) -> int:
        return self._failure_count

    @property
    def failure_rate(self) -> float:
        if self._run_count == 0:
            return 0.0
        return self._failure_count / self._run_count


def _gate_error(run_id: str, gate_id: str, error_type: str, error: str,
                awaiting: bool = False) -> HarnessResult:
    return HarnessResult(
        run_id=run_id, success=False, output=None,
        error=error, error_type=error_type, duration_ms=0,
        token_usage={}, cost_usd=0.0, lifecycle_states=[], retry_attempts=0,
        audit_events=[], sensor_results=[], awaiting_approval=awaiting,
        gate_id=gate_id, failure_report=None,
    )
