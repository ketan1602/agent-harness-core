from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any

from harness_core._callback import _HarnessMetricsCallback
from harness_core._store_factory import StoreBundle
from harness_core.audit import AuditEmitter
from harness_core.authority import DecisionAuthority
from harness_core.contract_spec import AgentContract
from harness_core.contracts import ContractValidator
from harness_core.cost import CostTracker
from harness_core.evaluator import GoalEvaluatorBase, NullGoalEvaluator
from harness_core.failure_classifier import FailureClassifier
from harness_core.lifecycle import AgentLifecycleState, LifecycleManager
from harness_core.logger import get_logger
from harness_core.retry import RetryPolicy, with_retry
from harness_core.schemas import HarnessConfig, HarnessResult
from harness_core.sensors import SensorRunner
from harness_core.signals import ApprovalRequiredSignal
from harness_core.stores.circuit_breaker import CircuitOpenError

logger = get_logger(__name__)
_classifier = FailureClassifier()


@dataclass
class _RunCtx:
    graph: Any
    agent_name: str
    agent_version: str
    config: HarnessConfig
    retry_policy: RetryPolicy
    validator: ContractValidator
    stores: StoreBundle
    sensors: SensorRunner
    contract: AgentContract | None
    authority: DecisionAuthority
    tool_registry: Any | None
    evaluator: GoalEvaluatorBase


async def execute_run(ctx: _RunCtx, input_data: dict, run_id: str) -> HarnessResult:
    """Core run logic — called by AgentHarness.run() and AgentHarness.resume()."""
    start = time.monotonic()
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    lifecycle = LifecycleManager(ctx.agent_name, run_id)
    audit = AuditEmitter(run_id, ctx.agent_name, ctx.agent_version,
                         trace_id=trace_id, span_id=span_id)
    cost = CostTracker(run_id, ctx.config)
    cb = _HarnessMetricsCallback()
    bound_log = logger.bind(trace_id=trace_id, span_id=span_id, run_id=run_id)

    try:
        checkpoint = await ctx.stores.checkpoint.load(run_id)
        if checkpoint is not None:
            input_data = checkpoint.state

        if await ctx.stores.circuit_breaker.is_open(ctx.agent_name):
            raise CircuitOpenError(f"Circuit open for {ctx.agent_name} — too many recent failures")

        validated_input = ctx.validator.validate_input(input_data)
        input_hash = AuditEmitter.hash(input_data)

        lifecycle.transition(AgentLifecycleState.READY, "input validated")
        if ctx.contract:
            audit.emit("contract_bound", ctx.contract.as_audit_payload())
        audit.emit_run_start(input_hash, ctx.validator.input_schema_name)
        lifecycle.transition(AgentLifecycleState.RUNNING, "starting execution")
        await ctx.stores.checkpoint.save(run_id, ctx.agent_name, input_data)

        graph_config = {
            "callbacks": [cb], "run_id": run_id,
            "configurable": {
                "tool_registry": ctx.tool_registry,
                "authority": ctx.authority,
                "trace_id": trace_id,
                "span_id": span_id,
            },
        }

        async def _invoke():
            return await ctx.graph.ainvoke(validated_input.model_dump(), config=graph_config)

        raw_output, attempts = await with_retry(_invoke, ctx.retry_policy, run_id, "graph_invoke")

        cost.record("total", cb.prompt_tokens, cb.completion_tokens)
        validated_output = ctx.validator.validate_output(raw_output)
        sensor_results = await ctx.sensors.run_all(validated_output)
        output_hash = AuditEmitter.hash(raw_output)
        duration_ms = int((time.monotonic() - start) * 1000)

        lifecycle.transition(AgentLifecycleState.COMPLETED, "output validated")
        audit.emit_run_complete(output_hash, True, cost.total_cost_usd())
        await ctx.stores.circuit_breaker.record_success(ctx.agent_name)
        await ctx.stores.checkpoint.delete(run_id)
        for event in audit.events():
            await ctx.stores.event_bus.publish(event)

        return HarnessResult(
            run_id=run_id, success=True, output=validated_output,
            error=None, error_type=None, duration_ms=duration_ms,
            token_usage=cost.summary(), cost_usd=cost.total_cost_usd(),
            lifecycle_states=lifecycle.state_history(), retry_attempts=attempts,
            audit_events=audit.events(),
            sensor_results=[r.as_dict() for r in sensor_results],
            awaiting_approval=False, gate_id=None, failure_report=None,
            trace_id=trace_id, span_id=span_id,
        )

    except ApprovalRequiredSignal as sig:
        duration_ms = int((time.monotonic() - start) * 1000)
        await ctx.stores.approval.create(sig.gate_id, run_id, sig.prompt)
        for event in audit.events():
            await ctx.stores.event_bus.publish(event)
        bound_log.info("approval_gate_raised", gate_id=sig.gate_id)
        return HarnessResult(
            run_id=run_id, success=False, output=None,
            error=sig.prompt, error_type="ApprovalRequiredSignal", duration_ms=duration_ms,
            token_usage=cost.summary(), cost_usd=cost.total_cost_usd(),
            lifecycle_states=lifecycle.state_history(), retry_attempts=0,
            audit_events=audit.events(),
            sensor_results=[], awaiting_approval=True, gate_id=sig.gate_id,
            failure_report=None, trace_id=trace_id, span_id=span_id,
        )

    except Exception as e:  # noqa: BLE001
        duration_ms = int((time.monotonic() - start) * 1000)
        error_type, error_msg = type(e).__name__, str(e)
        try:
            lifecycle.transition(AgentLifecycleState.FAILED, error_msg[:200])
        except Exception:  # noqa: BLE001, S110
            pass
        audit.emit_run_failed(error_msg, error_type, "unknown")
        await ctx.stores.circuit_breaker.record_failure(ctx.agent_name)
        for event in audit.events():
            await ctx.stores.event_bus.publish(event)
        report = _classifier.classify(run_id, error_type, error_msg)
        bound_log.error("harness_run_failed", agent=ctx.agent_name,
                        error_type=error_type, error=error_msg, category=report.category.value)
        return HarnessResult(
            run_id=run_id, success=False, output=None,
            error=error_msg, error_type=error_type, duration_ms=duration_ms,
            token_usage=cost.summary(), cost_usd=cost.total_cost_usd(),
            lifecycle_states=lifecycle.state_history(), retry_attempts=0,
            audit_events=audit.events(),
            sensor_results=[], awaiting_approval=False, gate_id=None,
            failure_report=report.as_dict(), trace_id=trace_id, span_id=span_id,
        )
