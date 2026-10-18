# Changelog

## [1.0.0] - 2026-09-20

### Added
- `AgentHarness` — core harness class wrapping any LangGraph compiled graph
- `LifecycleManager` — state machine with validated transitions (INITIALISING → READY → RUNNING → COMPLETED/FAILED)
- `RetryPolicy` + `with_retry` — configurable retry with linear/exponential/jittered backoff via Strategy dispatch table
- `ContractValidator` — Pydantic-based I/O schema validation with `ContractViolationError`
- `AuditEmitter` — structured audit event logging with SHA256 content hashing
- `CostTracker` — per-node token cost tracking fed automatically by `_HarnessMetricsCallback`
- `_HarnessMetricsCallback` — LangChain callback for automatic token capture across all graph nodes
- `load_config` — YAML configuration loader with env-var interpolation (`${VAR:-default}`)
- `get_logger` — structured logging via structlog (JSON in production, console in development)
