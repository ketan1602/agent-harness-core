# agent-harness-core

Foundation harness layer for the **Beyond the Model** series — a production-grade wrapper that adds operational capabilities to any LangGraph agent graph.

> **Every agent in the series (repos 01–09) installs this package and focuses purely on business logic. All operational concerns live here.**

Version 2.0 adds `harness_core.kernel`, a governed agent runtime with its own loop, tools, policy, approvals and evals ([below](#the-agent-kernel-20)). The 1.x API described next is unchanged.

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
pip install -e ".[dev]"      # from a checkout; Python 3.11 or newer
```

For reproducible installs pin a release tag of this repository. The base install is lean:
`langchain-core`, `pydantic`, `pyyaml`, `structlog` and `httpx`. Everything else is an extra.

| Extra | Adds | Needed for |
|---|---|---|
| `openai` | the official OpenAI SDK | `LLM_TRANSPORT=openai` (see below) |
| `stores` | asyncpg, redis, qdrant, neo4j, aio-pika | `build_stores` and `HealthChecker` against real backends |
| `kit` | openai, httpx, fastapi, uvicorn, python-dotenv | the experiment kit, gateway and `measure` CLI |
| `langgraph-adapter` | langgraph, langchain-openai | the LangGraph framework adapter |
| `llm-judge` | the OpenAI SDK | `LLMGoalEvaluator` |
| `probes` | opentelemetry-sdk, langgraph, openai | the native-agent probes |
| `autogen`, `openai-sdk`, `google-adk`, `strands` | the matching framework | the matching adapter (strands conflicts with the others on `openai`) |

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

## The Capability Model

`harness_core.capabilities` organises a harness as **ten capabilities in three planes**, each with a
contract, a reference implementation, and behavioural checks:

| Plane | Capabilities |
|---|---|
| Runtime | Execution, Knowledge, Context, Memory, Tools, Orchestration |
| Control | Policy & Governance |
| Assurance | Observability, Evaluation, Learning |

Loop: `Prepare -> Execute -> Observe -> Evaluate -> Improve`. Learning proposes; it never applies
without a human approval.

- `contracts/`: one async `Protocol` per capability.
- `reference/`: small in-memory implementations that define expected behaviour.
- `bridges.py`: the existing classes in this package (`RetryPolicy`, `ToolRegistry`, `AuditEmitter`,
  `SensorRunner`, `DecisionAuthority`) seen through those contracts.
- `alignment.py`: where every existing module sits in the model. Context and Learning had no home.
- `CapabilityHarness`: composes the ten around a model's decision, with a Tool pre-flight check,
  budgets, and **human-in-the-loop approval** (`resume`). It is distinct from `AgentHarness`, which
  wraps a LangGraph graph.
- `conformance/`: a kit of checks any implementation can be run through.

```python
from harness_core.capabilities import CapabilityHarness
from harness_core.capabilities.conformance import run_checks

results = await run_checks("memory", my_memory_factory)  # one result per check
paused = await harness.run(manifest, request)  # status "awaiting_approval"
done = await harness.resume(manifest, paused.trace_id, "supervisor-1")  # a human approves
```

Factory shapes for each capability are in `conformance/kit.py`. Known gaps in the bridges (agent
suspension, budget enforcement, callable approval) are recorded in
`tests/capabilities/test_conformance.py` as strict expected failures, so a closed gap is noticed.

---

> **Deprecated in 3.1.0 (removal in 4.0.0):** `DockerProvider` and `UnsafeLocalSandbox` emit a
> `DeprecationWarning` on construction. Use the aihub-sandbox MCP provider
> (aihub-harness-provider) in production and `harness_core.testing.fake_sandbox` in tests.

## The Agent Kernel (2.0)

`harness_core.kernel` is a synchronous agent runtime: a model, a loop and tools, with the controls
outside the model. Import from the subpackages; nothing is re-exported at the top level.

| Package | What it owns |
|---|---|
| `loop` | multi-step loop, hard limits, stuck detector, verify gate, checkpoints, resume; `run_interactive` and `run_yolo` drivers |
| `provider` | direct OpenAI-compatible client, classified errors, capped repair retry, credential seam, two transports |
| `auth` | OAuth 2.0 client-credentials and token-exchange sources that plug into `token_source` |
| `tools`, `skills` | file, search and shell tools with confinement and per-call risk; `SKILL.md` skills with three-level disclosure and a governed `write_skill` |
| `policy`, `approvals` | default-deny allow/ask/deny; a hardline blocklist nothing can override; a dangerous-pattern list; single-use call-bound approvals with expiry, prompters and YOLO |
| `memory` | `MEMORY.md` and `USER.md`, searchable session history, memory plugins; model-written memory is untrusted data |
| `mcp` | MCP client (stdio and streamable HTTP, tools only) with operator-set tiers and allow-list |
| `sandboxes` | Docker provider with fixed isolation flags, in-container file tools, backend selection |
| `scenarios` | support-agent tools with an argument-aware refund tier, and a small SQL toolset |
| `trace`, `subagents` | content-free traces, record and replay; sub-agents, including concurrent children under a shared budget ledger |
| `profile_spec`, `profiles`, `pilot` | strict profile spec (unknown keys rejected), coding profile and pilot |
| `evals` | case format, deterministic checks before an independent judge, baseline gate, mutation check |

The durable run engine and the kernel bridge are not part of core (3.0.0): they live in
`aihub-run-engine` (`aihub_run_engine`, `aihub_run_engine.bridge`). `harness_core.engine` and
`harness_core.bridge` are deleted outright (a plain `ModuleNotFoundError`).

**Model access** comes only from the environment, and a missing value is a loud error naming the
variable: `LLM_API_KEY`, `LLM_BASE_URL` (the OpenAI SDK convention, including any `/v1`) and
`LLM_MODEL`. There is no default address, key or model. If you run a gateway, pass
`token_source=` to supply the credential.

**Transport.** `LLM_TRANSPORT=httpx` (the default) sends no User-Agent of its own. Some endpoints
accept or reject a client by its identity: one tested endpoint answered the default `httpx` client
with 401 and the official OpenAI SDK with 200. The provider never impersonates another client.
Install the `openai` extra and set `LLM_TRANSPORT=openai` to use the real SDK, and run
`python -m harness_core.measure.cli gateway-ua` to see what your endpoint accepts.

```python
from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import Limits, build_loop
from harness_core.kernel.provider import OpenAICompatProvider
from harness_core.kernel.tools import SchemaTool, ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry


class LookupOrder(SchemaTool):
    name = "lookup_order"
    description = "Look up an order by id."
    parameters = {
        "type": "object",
        "properties": {"order_id": {"type": "string"}},
        "required": ["order_id"],
    }
    risk = RiskTier.READ

    def execute(self, arguments):
        return f"order {arguments['order_id']}: delivered late, total 150"


class IssueRefund(SchemaTool):
    name = "issue_refund"
    description = "Refund an order."
    parameters = {
        "type": "object",
        "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}},
        "required": ["order_id", "amount"],
    }
    risk = RiskTier.IRREVERSIBLE_WRITE

    def execute(self, arguments):
        return f"refunded {arguments['amount']} on {arguments['order_id']}"


approvals = InMemoryApprovals()
loop = build_loop(
    OpenAICompatProvider.from_env(),
    ToolRegistry([LookupOrder(), IssueRefund()]),
    InMemoryTelemetry(),
    allow=["lookup_order"],
    ask=["issue_refund"],
    approvals=approvals,
    limits=Limits(max_steps=8),
)
result = loop.run("Order O-1 arrived late. Refund 150 to the customer.")
print(result.status, result.stop_reason, result.tools_called)
if result.pending:
    approvals.decide(result.approval_request_id, "supervisor-1", True)
    result = loop.resume(result)
    print(result.status, result.stop_reason, result.tools_called)
```

This example was run against a live model: the order lookup is allowed, the refund stops at
`awaiting_approval`, and after the approver decides the run resumes and completes.

**Checking the safety floors.** The conformance suite (`tests/kernel/conformance`) has one test per
floor. The mutation check proves those tests can fail: it breaks each floor in a temporary copy of
the source and requires the suite to go red, and it never touches the real tree.

```bash
pytest tests/kernel/conformance
python -m harness_core.kernel.evals.mutation     # needs a source checkout
```

Rego mirror: `policy/rego/` holds an optional OPA version of the policy; the Python `decide()` is
the base and needs nothing else. Parity tests run when `HARNESS_OPA_TEST_URL` points at an OPA
server serving `harness/policy/decision`.

**Not in 2.0:** a Kubernetes sandbox provider, remote sandbox services, an MCP-served sandbox, MCP
resources, prompts, sampling and roots, a bridge (now in aihub-run-engine) that runs the kernel loop as a durable engine
activity, and memory wiring inside `build_loop` (the application passes memory in). The hardline and
dangerous lists are patterns, not containment: they do not see through interpreters (`python -c`)
or commands hidden behind variables, so run untrusted work in the container sandbox.

**Configuration.** Every name is read from the environment; a missing required value is a loud
error naming the variable.

| Variable | Meaning |
|---|---|
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | model endpoint (no defaults); `LLM_API_KEY` is optional when a `token_source` is given |
| `LLM_TRANSPORT` | `httpx` (default) or `openai` |
| `HARNESS_OIDC_TOKEN_URL` or `HARNESS_OIDC_ISSUER`, `HARNESS_OIDC_CLIENT_ID`, `HARNESS_OIDC_CLIENT_SECRET` | token source (`_AUDIENCE`, `_SCOPE` optional) |
| `HARNESS_HARDLINE_EXTRA` | JSON file of extra hardline patterns; adds rules, never removes one |
| `HARNESS_APPROVAL_TIMEOUT_S` | approval expiry in seconds (300 by default), then denied |
| `HARNESS_YOLO` | exactly `1` enables the auto-approving prompter; anything else is off |
| `HARNESS_SANDBOX`, `HARNESS_SANDBOX_IMAGE` | `local` or `docker`; the image has no default (`_MEMORY`, `_CPUS`, `_PIDS`, `_TIMEOUT_S`, `_PYTHON` optional) |
| `HARNESS_SUBAGENT_WORKERS` | concurrent children (default: the smaller of 4 and the number of specs) |
| `HARNESS_MEMORY_PLUGIN_TIMEOUT` | memory plugin timeout in seconds |
| `HARNESS_DEFER_MAX_TOOLS`, `HARNESS_DEFER_MAX_SCHEMA_CHARS` | deferred tool loading thresholds |
| `HARNESS_OPA_URL` | OPA endpoint for the optional Rego policy (no default) |
| `HARNESS_DEV_CONTENT`, `HARNESS_EVAL_RECORD` | development-only recording switches; must be exactly `1` |

**Running the checks that need real services.** They skip, and say so, when the service is absent.

```bash
HARNESS_SANDBOX_TEST_IMAGE=python:3.12-slim pytest tests/kernel/sandboxes -m docker   # a real container
HARNESS_OPA_TEST_URL=http://127.0.0.1:8181/v1/data/harness/policy/decision pytest tests/kernel/policy/test_opa_parity.py
LLM_API_KEY=... LLM_BASE_URL=... LLM_MODEL=... pytest -m live            # a real model
```

---

### Plugin registry

`harness_core.kernel.plugins` resolves a plugin by kind and name. Kinds are a closed set:
`channel`, `provider`, `sandbox`, `skill_source`; each is an entry-point group
`harness_core.plugins.<kind>`. `resolve(kind, name)` imports only that plugin and returns its class
or factory; a missing name raises `PluginError` listing the available names; a name from two
different targets raises; a plugin must expose its kind's methods (`ask`, `complete`, `create`,
`catalog`+`body`). `register(kind, name, obj)` adds one in code for tests. Built-ins:
channel `cli`, `callback`; provider `openai-compat`; sandbox `docker`; skill_source `directory`.
Memory plugins keep their own group, `harness_core.memory`.

### Summarization (optional, off by default)

`ProviderSummarizer(provider, max_chars)` turns any `Provider` into the `Summarizer` port. Switch
it on with `SummarizeConfig.from_env()`: `HARNESS_SUMMARIZE_COMPACTION=true` and/or
`HARNESS_SUMMARIZE_HISTORY=true`, bounded by `HARNESS_SUMMARIZE_MAX_CHARS` (default 600). Then wire
the one summarizer where enabled: `Compactor(summarizer=s)` and `HistorySearch(store, summarizer=s)`.
Summaries are derived data, never instructions; the summarizer's token and cost use is added to the
run's usage (via the `Compactor` that holds it) and a failure falls back to the existing behaviour.

## Durable agent runs

Moved to `aihub-run-engine` in 3.0.0 (`aihub_run_engine.bridge`). See that repo's README and
`docs/core-engine-names.md` for the name map.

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
- Removing or renaming a public name in a `harness_core.kernel` subpackage's `__all__`

---

## Contributing

See the [Beyond the Model series repo](https://github.com/ketan1602) for context and contribution guidelines.
