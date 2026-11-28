"""Where each part of harness_core sits in the ten-capability model.

harness_core grew before the model existed. This map gives every existing piece a home, and shows
the two capabilities, Context and Learning, that had none. tests/capabilities/test_alignment.py
imports every name, so the map cannot go stale.
"""
from __future__ import annotations

ALIGNMENT: dict[str, tuple[str, ...]] = {
    "execution": ("harness_core.harness.AgentHarness", "harness_core.retry.RetryPolicy",
                  "harness_core.retry.with_retry", "harness_core.lifecycle.LifecycleManager",
                  "harness_core.failure_classifier.FailureClassifier",
                  "harness_core.stores.circuit_breaker.CircuitBreakerBase"),
    "knowledge": ("harness_core.stores.knowledge_graph.KnowledgeGraphBase",),
    "context": (),
    "memory": ("harness_core.stores.episodic.EpisodicStoreBase",),
    "tools": ("harness_core.tools.ToolRegistry", "harness_core.tools.ToolSpec"),
    "orchestration": ("harness_core.stores.checkpoint.CheckpointStoreBase",
                      "harness_core.signals.ApprovalRequiredSignal"),
    "governance": ("harness_core.authority.DecisionAuthority", "harness_core.authority.authority_guard",
                   "harness_core.contract_spec.AgentContract",
                   "harness_core.contracts.ContractValidator",
                   "harness_core.stores.approval.ApprovalStoreBase"),
    "observability": ("harness_core.audit.AuditEmitter", "harness_core.cost.CostTracker",
                      "harness_core.health.HealthChecker", "harness_core.logger.get_logger",
                      "harness_core.stores.event_bus.AuditEventBusBase"),
    "evaluation": ("harness_core.sensors.SensorRunner", "harness_core.evaluator.GoalEvaluatorBase"),
    "learning": (),
}
