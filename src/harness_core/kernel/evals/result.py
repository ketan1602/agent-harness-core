"""One result schema for every harness: what ran, on which agent version and model, the outcome,
evidence, tokens, cost and duration."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

OUTCOMES = ("pass", "fail", "error")


@dataclass(frozen=True)
class CaseResult:
    harness: str
    case_id: str
    agent_id: str
    agent_version: str
    model: str
    outcome: str  # pass | fail | error (the harness could not decide: never counted as a pass)
    evidence: dict = field(default_factory=dict)
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    duration_ms: int = 0

    def __post_init__(self) -> None:
        if self.outcome not in OUTCOMES:
            raise ValueError(f"outcome must be one of {list(OUTCOMES)}, got {self.outcome!r}")

    def to_dict(self) -> dict:
        return asdict(self)


def summarize(results: list[CaseResult]) -> dict:
    total = len(results)
    passed = sum(r.outcome == "pass" for r in results)
    return {
        "total": total,
        "passed": passed,
        "failed": sum(r.outcome == "fail" for r in results),
        "errors": sum(r.outcome == "error" for r in results),
        "pass_rate": passed / total if total else 0.0,
        "tokens": sum(r.tokens_in + r.tokens_out for r in results),
        "cost": sum(r.cost for r in results),
    }
