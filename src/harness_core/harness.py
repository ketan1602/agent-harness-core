from __future__ import annotations

import time
import uuid
from typing import Any

from pydantic import BaseModel

from harness_core._callback import _HarnessMetricsCallback
from harness_core._store_factory import StoreBundle, build_stores
from harness_core.audit import AuditEmitter
from harness_core.config import load_config
from harness_core.contracts import ContractValidator
from harness_core.cost import CostTracker
from harness_core.lifecycle import AgentLifecycleState, LifecycleManager
from harness_core.logger import get_logger
from harness_core.retry import RetryPolicy, with_retry
from harness_core.schemas import HarnessConfig, HarnessResult
from harness_core.stores.circuit_breaker import CircuitOpenError

logger = get_logger(__name__)


class AgentHarness:
    """
    Wraps any LangGraph compiled graph with operational capabilities:
    lifecycle management, retry, I/O contract validation, audit logging,
    and automatic cost tracking via LangChain callbacks.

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
    ) -> None:
        self._graph = graph
        self._agent_name = agent_name
        self._agent_version = agent_version
        self._config = config or load_config(config_path)
        self._retry_policy = RetryPolicy(self._config)
        self._validator = ContractValidator(input_schema, output_schema)
        self._stores = stores if stores is not None else build_stores()
        self._run_count = 0
        self._failure_count = 0

    async def run(self, input_data: dict) -> HarnessResult:
        """Execute the graph with full operational wrapping. Never raises — always returns HarnessResult."""
        run_id = str(uuid.uuid4())
        start_time = time.monotonic()

        lifecycle = LifecycleManager(self._agent_name, run_id)
        audit = AuditEmitter(run_id, self._agent_name, self._agent_version)
        cost = CostTracker(run_id, self._config)
        cb = _HarnessMetricsCallback()

        try:
            if await self._stores.circuit_breaker.is_open(self._agent_name):
                raise CircuitOpenError(f"Circuit open for {self._agent_name} — too many recent failures")

            validated_input = self._validator.validate_input(input_data)
            input_hash = AuditEmitter.hash(input_data)

            lifecycle.transition(AgentLifecycleState.READY, "input validated")
            audit.emit_run_start(input_hash, self._validator.input_schema_name)
            lifecycle.transition(AgentLifecycleState.RUNNING, "starting execution")
            await self._stores.checkpoint.save(run_id, self._agent_name, input_data)

            async def _invoke():
                return await self._graph.ainvoke(
                    validated_input.model_dump(),
                    config={"callbacks": [cb], "run_id": run_id},
                )

            raw_output, attempts = await with_retry(
                _invoke, self._retry_policy, run_id, "graph_invoke",
            )

            cost.record("total", cb.prompt_tokens, cb.completion_tokens)
            validated_output = self._validator.validate_output(raw_output)
            output_hash = AuditEmitter.hash(raw_output)

            duration_ms = int((time.monotonic() - start_time) * 1000)
            lifecycle.transition(AgentLifecycleState.COMPLETED, "output validated")
            audit.emit_run_complete(output_hash, True, cost.total_cost_usd())
            await self._stores.circuit_breaker.record_success(self._agent_name)
            await self._stores.checkpoint.delete(run_id)
            for event in audit.events():
                await self._stores.event_bus.publish(event)
            self._run_count += 1

            return HarnessResult(
                run_id=run_id, success=True, output=validated_output,
                error=None, error_type=None, duration_ms=duration_ms,
                token_usage=cost.summary(), cost_usd=cost.total_cost_usd(),
                lifecycle_states=lifecycle.state_history(),
                retry_attempts=attempts, audit_events=audit.events(),
            )

        except Exception as e:  # noqa: BLE001
            duration_ms = int((time.monotonic() - start_time) * 1000)
            error_type, error_msg = type(e).__name__, str(e)
            try:
                lifecycle.transition(AgentLifecycleState.FAILED, error_msg[:200])
            except Exception:  # noqa: BLE001, S110
                pass
            audit.emit_run_failed(error_msg, error_type, "unknown")
            await self._stores.circuit_breaker.record_failure(self._agent_name)
            for event in audit.events():
                await self._stores.event_bus.publish(event)
            self._failure_count += 1
            logger.error("harness_run_failed", run_id=run_id, agent=self._agent_name,
                         error_type=error_type, error=error_msg)
            return HarnessResult(
                run_id=run_id, success=False, output=None,
                error=error_msg, error_type=error_type, duration_ms=duration_ms,
                token_usage=cost.summary(), cost_usd=cost.total_cost_usd(),
                lifecycle_states=lifecycle.state_history(),
                retry_attempts=0, audit_events=audit.events(),
            )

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
