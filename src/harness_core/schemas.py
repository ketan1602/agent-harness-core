from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field


@dataclass
class HarnessResult:
    """Result returned by AgentHarness.run()."""
    run_id: str
    success: bool
    output: Any | None
    error: str | None
    error_type: str | None
    duration_ms: int
    token_usage: dict
    cost_usd: float
    lifecycle_states: list[dict]
    retry_attempts: int
    audit_events: list[dict]


class HarnessConfig(BaseModel):
    """Loaded from harness YAML config."""
    harness_version: str = "1.0.0"

    startup_timeout_seconds: int = 30
    run_timeout_seconds: int = 120
    shutdown_timeout_seconds: int = 10

    max_retry_attempts: int = 3
    retry_strategy: str = "exponential"
    retry_base_delay_seconds: float = 1.0
    retry_max_delay_seconds: float = 30.0
    retryable_errors: list[str] = Field(default_factory=lambda: [
        "RateLimitError",
        "APITimeoutError",
        "APIConnectionError",
    ])

    audit_enabled: bool = True
    audit_include_input_hash: bool = True
    audit_include_output_hash: bool = True

    cost_tracking_enabled: bool = True
    input_price_per_m_tokens: float = 3.00
    output_price_per_m_tokens: float = 15.00
