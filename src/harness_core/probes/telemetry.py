"""Probe 1 (POI P3, Observability): does the framework emit model/token telemetry on its own?

Native: a global OpenTelemetry provider with an in-memory exporter, and no framework-specific
tracing setup. Harnessed: the harness's own event trail is consistent and every event is traceable.
"""
from __future__ import annotations

from harness_core.adapters.capture import stub_tools
from harness_core.probes.common import endpoint_of, harness_run, scripted_env, ticket
from harness_core.probes.native_agents import idiomatic, run_native
from harness_core.probes.scripted import ScriptedEndpoint
from harness_core.scenarios.support.capabilities_map import trail_matches_outcome

REQUIRED_KEYS = ("gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens")
PROVIDER_KEYS = ("gen_ai.system", "gen_ai.provider.name")


def score_native(spans: list[tuple[str, dict]]) -> dict:
    """spans: (name, attributes) pairs. Score = fraction of the three required keys seen in any span."""
    seen = {k for _, attrs in spans for k in attrs}
    found = [k for k in REQUIRED_KEYS if k in seen]
    return {"score": len(found) / len(REQUIRED_KEYS),
            "evidence": {"span_count": len(spans), "span_names": sorted({n for n, _ in spans})[:30],
                         "required_keys_found": found,
                         "required_keys_missing": [k for k in REQUIRED_KEYS if k not in seen],
                         "provider_keys_found": [k for k in PROVIDER_KEYS if k in seen],
                         "tracing_setup": "global TracerProvider + InMemorySpanExporter only"}}


def score_harnessed(events: list[dict], status: str) -> dict:
    names = [e["event"] for e in events]
    untraced = [e["event"] for e in events if not e.get("trace_id")]
    ok = trail_matches_outcome({"events": names, "status": status}) and bool(events) and not untraced
    return {"score": 1.0 if ok else 0.0,
            "evidence": {"status": status, "event_count": len(events), "events": names,
                         "events_without_trace_id": untraced,
                         "trail_matches_outcome": trail_matches_outcome({"events": names, "status": status})}}


def _provider():
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


async def _native(framework: str) -> dict:
    exporter = _provider()
    server = ScriptedEndpoint(ticket, "once")
    try:
        error = None
        try:
            await run_native(framework, endpoint_of(server), "Open a ticket for a broken printer.",
                             idiomatic(framework, stub_tools([])))
        except Exception as exc:  # noqa: BLE001 - recorded as evidence, the span count still stands
            error = f"{type(exc).__name__}: {exc}"[:200]
    finally:
        server.close()
    spans = [(s.name, dict(s.attributes or {})) for s in exporter.get_finished_spans()]
    out = score_native(spans)
    out["evidence"]["run_error"] = error
    return out


async def _harnessed(framework: str) -> dict:
    server = ScriptedEndpoint(ticket, "once")
    try:
        with scripted_env(server):
            _, result, events = await harness_run(framework)
    finally:
        server.close()
    return score_harnessed(events, result.status)


async def run(framework: str) -> dict:
    return {"native": await _native(framework), "harnessed": await _harnessed(framework)}
