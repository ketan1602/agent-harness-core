# agent-harness-core

Foundation harness layer for the **Beyond the Model** series — a production-grade wrapper that adds operational capabilities to any LangGraph agent graph.

> **Every agent in the series (repos 01–09) installs this package and focuses purely on business logic. All operational concerns live here.**

---

## What This Is

A standalone Python package that wraps any LangGraph `CompiledGraph` with:

| Capability | Component |
|---|---|
| State machine lifecycle | `LifecycleManager` |
| Configurable retry + backoff | `RetryPolicy`, `with_retry` |
| Pydantic I/O validation | `ContractValidator` |
| Structured audit trail | `AuditEmitter` |
| Automatic token cost tracking | `CostTracker` + `_HarnessMetricsCallback` |
| Structured logging | `get_logger` (structlog) |
| YAML config with env-var interpolation | `load_config` |

---

## Installation

```bash
pip install git+https://github.com/ketan1602/agent-harness-core.git@v1.0.0
```

---

## Quickstart

```python
from pydantic import BaseModel
from harness_core import AgentHarness, load_config

# 1. Define your I/O contracts
class MyInput(BaseModel):
    query: str

class MyOutput(BaseModel):
    answer: str

# 2. Build your LangGraph graph (business logic only)
# graph = StateGraph(...).compile(...)

# 3. Wrap it
harness = AgentHarness(
    graph=graph,
    agent_name="my-agent",
    agent_version="1.0.0",
    input_schema=MyInput,
    output_schema=MyOutput,
)

# 4. Run
result = await harness.run({"query": "What is 2+2?"})
print(result.success, result.output, result.cost_usd)
```

---

## Public API

| Name | Description |
|---|---|
| `AgentHarness` | Main wrapper class — call `.run(input_dict)` |
| `HarnessResult` | Dataclass returned by every `.run()` call |
| `HarnessConfig` | Pydantic config model — pass directly or load from YAML |
| `LifecycleManager` | Agent state machine |
| `AgentLifecycleState` | Enum: INITIALISING, READY, RUNNING, COMPLETED, FAILED, SHUTDOWN |
| `RetryPolicy` | Retry configuration — linear/exponential/jittered |
| `with_retry` | Async retry executor |
| `ContractValidator` | Pydantic I/O validator |
| `ContractViolationError` | Raised on schema mismatch |
| `AuditEmitter` | Structured audit event logger |
| `CostTracker` | Per-run token cost accumulator |
| `get_logger` | Returns a bound structlog logger |
| `load_config` | Loads `HarnessConfig` from YAML |

---

## Configuration Reference

Place `config/harness.yaml` at your project root (or pass `config_path=` to `AgentHarness`):

```yaml
harness:
  max_retry_attempts: 3
  retry_strategy: exponential          # linear | exponential | jittered
  retry_base_delay_seconds: 1.0
  retry_max_delay_seconds: 30.0
  retryable_errors:
    - RateLimitError
    - APITimeoutError
    - APIConnectionError

  run_timeout_seconds: 120

  audit_enabled: true
  cost_tracking_enabled: true
  input_price_per_m_tokens: 3.00      # claude-sonnet-4-6
  output_price_per_m_tokens: 15.00
```

Env-var interpolation is supported: `${MY_VAR:-default}`.

---

## Version Policy

This package follows semver. A breaking change is any of:
- Removing or renaming a name from `__all__`
- Changing the signature of `AgentHarness.__init__` or `.run()`
- Changing the fields of `HarnessResult`
- Changing the YAML config key names under `harness:`

---

## Contributing

See the [Beyond the Model series repo](https://github.com/ketan1602) for context and contribution guidelines.
