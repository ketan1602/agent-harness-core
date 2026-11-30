"""Reference Assurance plane: Observability, Evaluation, Learning."""
from __future__ import annotations

from uuid import uuid4


class ReferenceObservability:
    """Records events; every event carries a span_id and keeps its run_id and trace_id."""

    def __init__(self) -> None:
        self._records: list[dict] = []

    async def record(self, event: str, attributes: dict) -> None:
        self._records.append({"event": event, "span_id": uuid4().hex[:16], **attributes})

    async def events(self, run_id: str) -> list[dict]:
        return [e for e in self._records if e.get("run_id") == run_id]


class ReferenceEvaluation:
    async def evaluate(self, trajectory: list[dict], expected: dict) -> dict:
        actual = trajectory[-1] if trajectory else {}
        mismatches = sorted(k for k, v in expected.items() if actual.get(k) != v)
        return {"passed": not mismatches, "actual": actual, "expected": expected,
                "mismatches": mismatches}


class ReferenceLearning:
    """Proposes improvements from evidence. Applying one requires an approval id."""

    def __init__(self) -> None:
        self.applied: list[tuple[dict, str]] = []

    async def propose_improvement(self, evaluation: dict) -> dict:
        return {"id": uuid4().hex, "status": "proposed", "evidence": evaluation}

    async def apply_improvement(self, proposal: dict, approval_id: str | None = None) -> None:
        if not approval_id:
            raise PermissionError("approval required")
        self.applied.append((proposal, approval_id))
