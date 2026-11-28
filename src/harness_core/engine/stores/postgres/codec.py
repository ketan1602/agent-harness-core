"""Row <-> model conversion for the Postgres store."""

from dataclasses import asdict

from harness_core.engine.models import Budget, Lease, Run, Signal, Step, Timer, Usage, Wait

RUN_COLS = (
    "run_id", "owner", "actor", "workflow_hash", "state", "reason", "parent_run_id",
    "depth", "max_steps", "max_tokens", "max_cost", "max_wall_s", "usage_steps",
    "usage_tokens", "usage_cost", "deadline_at", "cancel_requested_at", "dedupe_key",
    "caller", "correlation_id", "epoch", "created_at", "updated_at",
)  # fmt: skip
_BUDGET_COLS = ("max_steps", "max_tokens", "max_cost", "max_wall_s")


def run_params(r: Run) -> dict:
    d = {k: v for k, v in asdict(r).items() if k not in ("budget", "usage")}
    d.update(asdict(r.budget))
    d.update(usage_steps=r.usage.steps, usage_tokens=r.usage.tokens, usage_cost=r.usage.cost)
    return d


def to_run(row: dict) -> Run:
    fields = {k: row[k] for k in RUN_COLS if not k.startswith(("max_", "usage_"))}
    usage = Usage(row["usage_steps"], row["usage_tokens"], row["usage_cost"])
    budget = Budget(**{k: row[k] for k in _BUDGET_COLS})
    return Run(**fields, budget=budget, usage=usage)


def to_model(cls, row: dict):
    return cls(**{k: row[k] for k in cls.__dataclass_fields__})


MODELS = {"step": Step, "wait": Wait, "signal": Signal, "timer": Timer, "lease": Lease}
