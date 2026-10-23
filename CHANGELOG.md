# Changelog

## [1.5.0] - 2026-10-24

Additive. Nothing in 1.4.0 changes behaviour or public API.

### Added
- `harness_core.adapters`: the framework seam, stub-tool capture, registry and one adapter each for
  LangGraph, AutoGen, OpenAI Agents SDK, Google ADK and Strands (with the adapter-contract guard).
- `harness_core.gateway`: the harness-owned model gateway (app, upstream, recorder, server) and
  `diagnostics` (User-Agent probe).
- `harness_core.scenarios.support`: the 16-case support-agent scenario, runners, state read-back and
  capability mapping; `cases.json` ships as package data.
- `harness_core.measure`: store, stats, matrix, inventory, panel, gateway arm, native-probe scores,
  and the run logic (`runs`, `arm`, `panel_runner`, `inventory_runner`, `probes_runner`) behind one CLI:
  `python -m harness_core.measure.cli <matrix|inventory|panel|gateway-arm|probes|gateway-ua>`.
- `harness_core.probes`: native probes (telemetry, runaway, tools) and the scripted endpoint.
- `harness_core.testing`: `fake_endpoint`, `fake_llm`, `gateway_upstream` test doubles.
- Optional extras: `kit`, `langgraph-adapter`, `autogen`, `openai-sdk`, `google-adk`, `strands`,
  `probes`. There is deliberately no all-in-one extra: Strands conflicts with the others on `openai`.

### Changed
- The measurements directory is `Path.cwd() / "measurements"` by default. The override env var is
  now `HARNESS_MEASUREMENTS_DIR` (absolute, or relative to the working directory); it replaces the
  article repo's `ENG06_MEASUREMENTS_DIR`.

## [1.4.0] - 2026-10-18

### Added
- `harness_core.capabilities`: the Enterprise Agentic Harness Model, ten capabilities in three planes.
  Async Protocol contracts, in-memory reference implementations, bridges onto `RetryPolicy`,
  `ToolRegistry`, `DecisionAuthority`, `AuditEmitter` and `SensorRunner`, an alignment map of every
  existing module to a capability, and `CapabilityHarness`, which composes them with a Tool
  pre-flight check, budgets and human-in-the-loop approval (`resume`, `rejected` status).
- `harness_core.capabilities.conformance`: a kit of behavioural checks any capability
  implementation can be run through.
- `ToolRegistry.check`: authorise and validate a tool call without executing it.

### Changed
- **Breaking:** `LLMGoalEvaluator` uses any OpenAI-compatible API. It reads `LLM_API_KEY`,
  `LLM_BASE_URL` (both required) and `LLM_MODEL`, replacing `AIREFINERY_API_KEY` and `AIR_MODEL`.
  The SDK is the optional `llm-judge` extra.

### Fixed
- **Behaviour change:** `ToolRegistry(allowed_tools=[])` allowed every tool (fail-open). `None` still
  allows every registered tool; a list, including an empty one, now allows exactly those.
- `ToolRegistry.dispatch` could not call a tool that has an argument named `name`; `name` and
  `authority` are now positional-only.
- `AgentHarness` could not be constructed after the evaluator commit (a required `evaluator` was
  never supplied). It now accepts an optional evaluator and defaults to `NullGoalEvaluator`.

### Notes
- Entries for 1.1.0 to 1.3.0 were not recorded here.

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
