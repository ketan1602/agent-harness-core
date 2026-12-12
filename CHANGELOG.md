# Changelog

## [3.2.0] - 2026-12-12

### Added
- Optional governed layout for the memory layer (HARN-REQ-1). `MemoryLayer(files, records=callable, layout="governed", layout_options={...})` adds one more untrusted-data block built from structured recall: IN FORCE (most authoritative first, authority shown), NO LONGER HOLDS (content and reason), PROPOSALS NOT YET DECIDED, and STATEMENTS FROM SOURCES WITH NO AUTHORITY (capped, most recent). It states the authority order and never what to decide; a proposal is never placed in force. Without `records` nothing changes.
- `harness_core.kernel.memory.recall`: the `RecallRecord` protocol (the kernel does not import the memory platform) and the plain `Record` fixture type. `layouts`: a registry (`register_layout`, `get_layout`, `render_records`); the governed layout is one registered entry. The record block is not cut by the token budget, because dropping an in-force or retired record would change what holds.

### Includes
- The 3.1.1 fixes below, merged into this release (3.2.0 was first tagged without them).

## [3.1.1] - 2026-11-30

### Fixed
- `list_dir` treats an empty or missing `path` as the workspace root (it answered "invalid path" to `""`, which models use for the root); the description says to use `.` or omit it.
- A policy denial of `shell` now names the allowed commands (`deny_hint`), and the tool description lists them. The coding profile passes its `SHELL_ALLOWED` list through `workspace_tools(..., shell_allowed=...)`; other callers are unchanged (no hint by default). Found by the first live runs through the model gateway, where gpt-oss lost steps to both.

## [3.1.0] - 2026-11-30

### Deprecated
- `DockerProvider` and `UnsafeLocalSandbox` (alias `LocalSandbox`; also reached through
  `HARNESS_SANDBOX=docker|local` and the `docker` sandbox plugin) emit a `DeprecationWarning` on
  construction. Removal in 4.0.0. Behaviour and public names are unchanged; the Docker helper
  modules (`docker_args`, `docker_config`, ...) are internal to `DockerProvider` and go with it.
  Replacements: the aihub-sandbox MCP provider (aihub-harness-provider) in production, and the
  in-memory fake below in tests. Core has no docker dependency.

### Added
- `harness_core.testing.fake_sandbox`: `FakeSandboxProvider` / `FakeSandbox`, an in-memory
  implementation of the sandbox port (`create(*, network)`, `exec`, `put_archive`, `put_file`,
  `get_file`, `close`) with an optional scripted `exec` responder and recorded calls.
- LLM summarization over the provider port, additive and **off by default** (no behaviour change
  unless switched on). `harness_core.kernel.summarize`: `SummarizeConfig.from_env`,
  `ProviderSummarizer` (the existing `Summarizer` port, built over any `Provider`) and `derive`.
  - `HARNESS_SUMMARIZE_COMPACTION` (`true`/`false`): compaction stubs carry a summary of the
    elided tool result (`derived=true summary=...`). The goal, approvals, checkpoints and
    call/result pairs are untouched; on summarizer failure the plain stub is used and a warning
    with the call id is logged.
  - `HARNESS_SUMMARIZE_HISTORY` (`true`/`false`): `HistorySearch(store, summarizer=...)` returns a
    bounded summary of the hits, marked as derived data (not instructions), with the session ids;
    the raw hits on failure.
  - `HARNESS_SUMMARIZE_MAX_CHARS` (40-4000, default 600). Bad values raise `ConfigError`.
  - Summarizer tokens and cost are added to the run's usage (`RunResult`) at the next model call.

## [3.0.0] - 2026-11-30

Breaking release: the durable engine and the kernel bridge leave core. Core is the agent kernel
only (loop, tools, policy, approvals, evals, memory, skills, subagents); it has no persistence.

### Removed
- `harness_core.engine` and `harness_core.bridge`. Both packages are deleted outright: no
  tombstone modules and no `ImportError` shims, so importing either is a plain `ModuleNotFoundError`.
  Every other `harness_core.*` import path is unchanged.
  Use `aihub_run_engine` (engine) and `aihub_run_engine.bridge` (bridge); the name-by-name map is
  `docs/core-engine-names.md` in aihub-run-engine (the new home). Core never depends on aihub-run-engine; the
  dependency runs the other way.
- Extras `postgres` and `engine-api` (they only served the engine). Install them from
  `aihub-run-engine`.
- Environment names of the removed engine, renamed in aihub-run-engine:
  `HARNESS_ENGINE_DATABASE_URL`, `_LEASE_TTL_S`, `_OWNER_LIMIT`, `_ACTIVITIES`, `_WORKER_ID`,
  `_TEST_DSN` become `AIHUB_RUN_ENGINE_*`; `HARNESS_ENGINE_JWT_ISSUER` becomes
  `AIHUB_RUN_ENGINE_OIDC_ISSUER`, `HARNESS_ENGINE_JWT_AUDIENCE` becomes
  `AIHUB_RUN_ENGINE_AUDIENCE`, `HARNESS_ENGINE_AUTH` becomes `AIHUB_RUN_ENGINE_AUTH`;
  `HARNESS_ENGINE_JWKS_URL` is gone (the JWKS is discovered from the issuer).
- Core's engine API auth settings (`AuthConfig` in `engine/api/auth_config.py`): not carried over;
  aihub-run-engine keeps its own issuer discovery.

### Added
- `harness_core.kernel.plugins`: one entry-point registry for channel, provider, sandbox and
  skill_source plugins (four kinds; there is no trigger_source kind, because aihub-run-engine already
  owns trigger sources in `triggers/registry.py`) (groups `harness_core.plugins.<kind>`). Memory plugins
  are unchanged. Core's built-ins are registered through it.

- `Makefile` targets `opa-test`, `parity` (starts a real OPA, `openpolicyagent/opa:1.21.1`, the
  version the live aihub-gateway runs, and runs the policy parity tests against it) and
  `eval-gate`.

### Contract names that differ from the retired aihub-harness
`aihub-harness` is superseded by core plus `aihub-harness-provider`. Its promise that names would
not change without a major version is honoured here, in this major version. Where a name differs:
- Environment (the provider keeps an alias table, `AIHUB_*` read as the core name when the core
  name is unset): `AIHUB_HARNESS_SANDBOX_TIMEOUT_S` to `HARNESS_SANDBOX_TIMEOUT_S`;
  `AIHUB_HARNESS_DEFER_MAX_TOOLS` and `_MAX_SCHEMA_CHARS` to `HARNESS_DEFER_MAX_TOOLS` and
  `HARNESS_DEFER_MAX_SCHEMA_CHARS`; `AIHUB_HARNESS_DEV_CONTENT` to `HARNESS_DEV_CONTENT`;
  `AIHUB_HARNESS_EVAL_RECORD` to `HARNESS_EVAL_RECORD`; `AIHUB_HARNESS_KEYCLOAK_ISSUER`,
  `_CLIENT_ID`, `_CLIENT_SECRET` to `HARNESS_OIDC_ISSUER`, `HARNESS_OIDC_CLIENT_ID`,
  `HARNESS_OIDC_CLIENT_SECRET`; `AIHUB_OPA_URL` to `HARNESS_OPA_URL`; `AIHUB_OPA_TEST_URL` to
  `HARNESS_OPA_TEST_URL`. Not aliased: `AIHUB_HARNESS_SANDBOX` (values `container` and
  `unsafe-local-for-tests`) has different values from core's `HARNESS_SANDBOX` (`docker`, `local`).
- Rego: package `aihub.harness` (rule `decision`) is now `harness.policy` (rule `decision`, split
  into `decision.rego`, `lexical.rego`, `resolved.rego`); the data path changes from
  `/v1/data/aihub/harness/decision` to `/v1/data/harness/policy/decision`. The aihub-gateway queries
  neither (it queries `aihub/authz`), so no live consumer is affected.
- `SEED_FILE` is now `SEED_PATH` (`harness_core.kernel.pilot`). `load_pilot_cases(evals_dir)` is
  now `load_pilot_cases(seed_file=None)`; `run_pilot_case` requires `sandbox_factory=`.
- Import paths: `aihub_harness.*` to `harness_core.kernel.*` (for example `baseline`, `fakes`,
  `gate_config` to `kernel.evals`; `file_approvals` to `kernel.approvals.file`;
  `tools.UnsafeLocalSandbox` to `kernel.tools.local_sandbox`).
- Scripts replaced by modules: `scripts/eval_gate.py` by `python -m harness_core.kernel.evals.gate`;
  `scripts/mutation_check.py` by `python -m harness_core.kernel.evals.mutation`;
  `scripts/trace_to_case.py` by `case_from_trace`, `suite_doc` and `dump_suite` in
  `harness_core.kernel.trace.regression`.
- Moved to `aihub-harness-provider` (platform wiring, not core): `GatewayChat`, `GatewayJudge`
  (now a `ChatJudge` subclass), `HttpMcpClient`, `McpSandboxProvider`, `McpSandbox`,
  `load_mcp_tools`, `wire_name`, `tier_from_annotations`. The MCP sandbox provider registers as
  sandbox plugin `aihub-mcp`. Its sandbox handle follows core's port (`exec`, `put_archive`,
  `put_file`, `get_file`); `create(template, *, network)` is `create(*, network)` with `template`
  a constructor argument.

### Note for consumers pinned to the old layout
Projects that import `harness_core.engine` or `harness_core.bridge` (for example the
cognitive-load-audit durable demo) fail with `ModuleNotFoundError` on core 3.x; they keep working only on a pin of core below 3.0.0 (it pins v2.0.0).

## [2.1.0] - 2026-11-28

Additive release: no existing name changes. `harness_core.engine` and `harness_core.kernel` stay
independent (neither imports the new package).

### Added: `harness_core.bridge`, the kernel loop as a durable engine activity
- `BridgeActivity` runs the kernel loop for a claimed engine run and is registered with the
  engine worker by `register_agent_activity`. A run can wait hours for a human approval, survive
  a worker crash, honour cancel and budget, and resume from its last checkpoint.
- **Durable approval**: at an `awaiting_approval` stop the activity opens an engine approval wait on
  the kernel request id and returns, which frees the lease. A grant, a denial or an expiry
  re-queues the run and the next claim resumes it. `EngineApprovals` is the kernel `Approvals`
  interface over the settled engine wait, so a decision made through the engine (or its HTTP
  API) is what `resume` sees; grants stay single use and bound to the full call hash.
- **Budget and cancel**: kernel `Limits` come from the run's `Budget` (`limits_from_budget`);
  tokens and cost are reported to the engine at every kernel step; a cancel stops the loop at the
  next step boundary and the run ends cancelled.
- **Crash and fencing**: every write passes the lease fence first, so a stale worker is stopped
  (`StaleEpoch` is never swallowed). Tool calls are journalled by call id: a completed call is not
  executed again after a crash, and a non-idempotent call left in doubt ends the run
  `needs_human`.
- `RunPayloads` keeps the task, tools, policy, provider and checkpoints on the application side
  (`InMemoryPayloads`, `DirectoryPayloads`). The engine journal receives only ids, hashes,
  counts, statuses and usage.
- **Approval loops end**: `BridgeConfig.max_approval_rounds` (default 3) caps the approval requests
  one run may raise; past it the run ends failed `approval_rounds_exceeded` and the pending call is
  recorded as never executed. The kernel's stuck detector is seeded from the history on every
  segment, so a repeated denied call trips it across a park or a crash.
- Kernel stop reasons map to engine outcomes by one table (`OUTCOMES`); counters for segments,
  approvals waited and resumed, and resumes after a crash.

## [2.0.0] - 2026-11-28

Breaking release, because the install changes. The 1.x public API (`harness_core.__all__`) is
unchanged. New code lives in two new namespaces, `harness_core.kernel` and `harness_core.engine`;
nothing is re-exported from the top level.

### Added: `harness_core.kernel`, a synchronous agent kernel
- `loop`: multi-step loop with hard limits (steps, cost, tokens, wall clock), a stuck-call
  detector, a verify gate, checkpoints and resume; `build_loop`; `run_interactive` and `run_yolo`.
- `provider`: a direct OpenAI-compatible client configured only from `LLM_API_KEY`,
  `LLM_BASE_URL` and `LLM_MODEL` (no defaults), classified errors, a capped repair retry, a
  `token_source` seam, a transport choice (`LLM_TRANSPORT=httpx|openai`), and translation of the
  loop's internal history to the OpenAI wire format.
- `auth`: OAuth 2.0 client-credentials and RFC 8693 token-exchange sources with caching, one
  refresh under concurrency, issuer discovery, and a secrecy guarantee (no secret or token in logs,
  reprs or exceptions).
- `tools`, `skills`: file, search and shell tools with confinement and per-call risk; deferred tool
  loading; `SKILL.md` skills following the Agent Skills convention, with three levels of
  progressive disclosure, hash pinning, and `write_skill`, which always needs a human approval.
- `policy`, `approvals`: default-deny allow/ask/deny with risk tiers and path confinement; a
  **hardline blocklist that nothing can override** (not an allow rule, an approval, a permissive
  policy, resume, or YOLO) and a **dangerous-pattern list** that always needs approval; approvals
  that are single use, call-bound and never grantable by the run's own actor; **approval expiry
  (300 s by default, then denied)**; CLI and callback prompters; **YOLO** auto-approval that
  skips the prompt but can never lift a hardline refusal or a deny. An optional Rego mirror ships
  as package data.
- `memory`: `MEMORY.md` and `USER.md`, searchable session history on SQLite FTS5, and a plugin
  seam with failure isolation. Text the model wrote earlier re-enters the prompt as untrusted
  data, never as an instruction.
- `mcp`: a Model Context Protocol client (stdio and streamable HTTP; tools only) whose tool tiers
  and allow-list come only from the operator, with schema validation before sending and
  untrusted, scrubbed results.
- `sandboxes`: a Docker provider with fixed isolation flags (no network, all capabilities
  dropped, read-only root, non-root, limits), a sandbox client, file tools that run inside the
  container, and backend selection by `HARNESS_SANDBOX`.
- `scenarios`: the support-agent ("spine") tools and a small SQL toolset, with an argument-aware
  refund tier so a business threshold such as "refunds above N need a supervisor" is expressed in
  the kernel.
- `trace`, `subagents`: content-free traces with record, replay and regression; sub-agents with a
  narrowed tool list, and `spawn_many` for **concurrent children** under a thread-safe budget
  ledger.
- `profile_spec`, `profiles`, `pilot`: a strict profile spec (unknown keys rejected, non-deny
  default reported), a coding profile and a pilot with 30 seed cases.
- `evals`: case format, deterministic checks before an independent judge, baseline gate, and a
  mutation check (`python -m harness_core.kernel.evals.mutation`) that breaks each of 19 safety
  floors in a temporary copy and requires the conformance suite to go red.

### Added: `harness_core.engine`, a durable run engine
Step journal, leases with fencing, durable waits (approval, event, timer, child run), signals,
cancel, deadline, budget, child runs, fair claim, a transactional outbox with relay, audit with
redaction, a worker (`python -m harness_core.engine.worker`) and triggers. In-memory store in the
base install; Postgres store and HTTP API (JWT-validated) as the `postgres` and `engine-api` extras.
It never runs the agent loop and does not import `harness_core.kernel`.

### Changed (breaking)
- Lean install. The base dependencies are now `langchain-core`, `pydantic`, `pyyaml`, `structlog`
  and `httpx`. The database and queue clients moved to the `stores` extra, `langgraph` to
  `langgraph-adapter` and `probes`, and `python-dotenv` to `kit`. `anthropic` and
  `langchain-anthropic` were unused and are removed. Measured on Python 3.14 (macOS): the base
  install went from 65 packages and 211 MB (1.5.1) to 36 packages and 62 MB.
- Install the `stores` extra if you use `build_stores` or `HealthChecker` against real backends.
- New extras: `openai`, `postgres`, `engine-api`, `test-interop`, `stores`.

### Fixed
- An unused import in `_run_executor.py`.

### Verified against real services (not only test doubles)
- A live model: a two-turn tool round trip through the provider, and the kernel quickstart
  (lookup, refund held at "ask", approved, resumed, completed). A live model attempting
  `delete_database` with the tool allow-listed and YOLO on was refused (`hardline`).
- A real `postgres:16`: the engine's full suite including all 52 conformance tests on Postgres.
- A real container (`python:3.12-slim`): the 11 Docker sandbox isolation tests.
- A real OPA 1.21.1: the Rego unit tests and 44 Python-versus-Rego parity tests.
- Real MCP servers built with the official SDK, over stdio and streamable HTTP.

### Notes
- Some OpenAI-compatible endpoints accept or reject a client by its User-Agent. One tested
  endpoint rejected the default `httpx` identity with 401 and accepted the official OpenAI SDK. The
  provider never impersonates another client: set `LLM_TRANSPORT=openai` (with the `openai`
  extra) to use the real SDK, and run `python -m harness_core.measure.cli gateway-ua` to see what
  your endpoint accepts.
- The hardline and dangerous lists are pattern-based, not containment: they do not see through
  interpreters (`python -c ...`) or commands hidden behind variables. Run untrusted work in the
  container sandbox.
- Not included: a Kubernetes sandbox provider, remote sandbox services, an MCP-served sandbox, MCP
  resources/prompts/sampling/roots, a bridge that runs the kernel loop as a durable engine
  activity, and memory wiring inside `build_loop` (the application passes memory in).

## [1.5.1] - 2026-10-24

Additive fix. Nothing in 1.4.0 changes behaviour or public API.

Real models exposed three harness gaps, each of which hit a framework-independent step:
- gpt-4o-mini names tools with a provider prefix (`functions.issue_refund`); the harness refused the
  name as unknown, so legitimate refunds were blocked.
- llama-3.1-70b sends numbers as strings (`"amount": "150"`); the approval rule compared a str with a
  float and raised inside the harness.
- A reasoning model sometimes replies with two JSON objects; `parse_decision` raised `Extra data`.

### Fixed
- `adapters.normalize.normalize_choice`: two strict rules (strip a leading `functions.`; convert a
  numeric string to the declared int/float parameter). Applied to every decision, for every framework
  and for the plain client. Unknown tool names stay unknown; anything else is left untouched.
- The approval rule fails closed: a non-numeric `amount` needs approval and never raises.
- `parse_decision` takes the first complete JSON object in the reply.

### Added
- Every applied normalization is recorded: `ModelTrace.normalized`, `normalizations` on each run
  record, `normalized_decisions` / `normalizations_by_kind` in the gateway arm, and a per-model
  `normalization` block in the panel. All additive.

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
  `LLM_BASE_URL` (both required) and `LLM_MODEL`, replacing the earlier vendor-specific variables.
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
