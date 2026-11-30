"""Assurance plane contracts: observe, evaluate, improve."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ObservabilityHarness(Protocol):
    async def record(self, event: str, attributes: dict) -> None: ...
    async def events(self, run_id: str) -> list[dict]: ...


@runtime_checkable
class EvaluationHarness(Protocol):
    async def evaluate(self, trajectory: list[dict], expected: dict) -> dict: ...


@runtime_checkable
class LearningHarness(Protocol):
    async def propose_improvement(self, evaluation: dict) -> dict: ...
    async def apply_improvement(self, proposal: dict, approval_id: str | None = None) -> None: ...
