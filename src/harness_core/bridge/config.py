"""Bridge configuration. Nothing here has a default address, key or model name."""

import math
from dataclasses import dataclass, field

from harness_core.engine.ports import Metrics
from harness_core.engine.testkit.metrics import NullMetrics
from harness_core.kernel.loop import Limits
from harness_core.kernel.protocols import Telemetry


@dataclass(frozen=True)
class BridgeConfig:
    """telemetry: the kernel trace sink (content-free events). approval_timeout_s: how long an
    engine approval wait lasts before it expires (None = never); it is required, so the choice
    is always explicit. max_approval_rounds: approval requests one run may raise (denied ones
    included) before it ends failed `approval_rounds_exceeded`. base_limits: kernel limits for fields the run's Budget leaves unset."""

    telemetry: Telemetry
    approval_timeout_s: float | None
    base_limits: Limits = field(default_factory=Limits)
    metrics: Metrics = field(default_factory=NullMetrics)
    max_approval_rounds: int = 3

    def __post_init__(self) -> None:
        t = self.approval_timeout_s
        if t is not None and (not math.isfinite(t) or t <= 0):
            raise ValueError("approval_timeout_s must be None or a positive, finite number")
        rounds = self.max_approval_rounds
        if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1:
            raise ValueError("max_approval_rounds must be an integer of at least 1")
