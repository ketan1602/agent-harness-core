import hashlib
import json
from datetime import UTC, datetime

from harness_core.logger import get_logger

logger = get_logger(__name__)


class AuditEmitter:
    """Emits structured audit events for every significant harness action."""

    def __init__(
        self,
        run_id: str,
        agent_name: str,
        agent_version: str,
        trace_id: str = "",
        span_id: str = "",
    ) -> None:
        self._run_id = run_id
        self._agent_name = agent_name
        self._agent_version = agent_version
        self._trace_id = trace_id
        self._span_id = span_id
        self._events: list[dict] = []

    def emit(self, event_type: str, payload: dict) -> None:
        self._emit(event_type, **payload)

    def emit_run_start(self, input_hash: str, input_schema_version: str) -> None:
        self._emit("run_start", input_hash=input_hash, input_schema_version=input_schema_version)

    def emit_node_entry(self, node_name: str, state_hash: str) -> None:
        self._emit("node_entry", node_name=node_name, state_hash=state_hash)

    def emit_node_exit(self, node_name: str, state_hash: str, duration_ms: int) -> None:
        self._emit("node_exit", node_name=node_name, state_hash=state_hash, duration_ms=duration_ms)

    def emit_decision(
        self, node_name: str, decision_type: str, decision_value: str, reasoning: str
    ) -> None:
        self._emit("decision", node_name=node_name, decision_type=decision_type,
                   decision_value=decision_value, reasoning=reasoning)

    def emit_run_complete(self, output_hash: str, success: bool, total_cost_usd: float) -> None:
        self._emit("run_complete", output_hash=output_hash, success=success,
                   total_cost_usd=total_cost_usd)

    def emit_run_failed(self, error: str, error_type: str, node_name: str) -> None:
        self._emit("run_failed", error=error, error_type=error_type, node_name=node_name)

    def events(self) -> list[dict]:
        return self._events.copy()

    def _emit(self, event_type: str, **kwargs) -> None:
        event = {
            "event_type": event_type,
            "timestamp": datetime.now(UTC).isoformat(),
            "run_id": self._run_id,
            "trace_id": self._trace_id,
            "span_id": self._span_id,
            "agent_name": self._agent_name,
            "agent_version": self._agent_version,
            **kwargs,
        }
        self._events.append(event)
        logger.info(event_type, **{k: v for k, v in event.items() if k != "event_type"})

    @staticmethod
    def hash(data: object) -> str:
        """SHA256 of JSON-serialised data, first 16 chars."""
        serialised = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialised.encode()).hexdigest()[:16]
