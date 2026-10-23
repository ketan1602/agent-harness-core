"""The `gateway-arm` command: every framework with and without the harness-owned gateway.

Every framework goes through the same gateway; the direct arm is only the control.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.metadata as md
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from harness_core.adapters import registry
from harness_core.measure import store
from harness_core.measure._emit import Emit, silent
from harness_core.measure.gateway_arm import build_gateway_arm
from harness_core.measure.panel import slugify
from harness_core.measure.runs import (
    DISTS,
    FAKE_MODEL,
    case_record,
    error_record,
    importable,
    run_file,
)
from harness_core.scenarios.support.cases import load_cases, run_case

DESCRIPTION = """Run the 16-case scenario for each framework with and without the harness-owned
gateway. Every framework goes through the same gateway; the direct arm is only the control.

Usage: gateway-arm --model ID [--model ID ...] [--repeats N] [--framework NAME ...]
           [--fake-endpoint] [--summary-only]
"""
ENV_KEYS = ("LLM_BASE_URL", "LLM_API_KEY")


def route(base_url: str, api_key: str) -> dict:
    """The only thing that differs between arms: where LLM_BASE_URL/LLM_API_KEY point. Same for every framework."""
    return {"LLM_BASE_URL": base_url, "LLM_API_KEY": api_key}


async def run_arm(framework: str, model: str, repeats: int, env: dict, routing: str,
                  recorder=None) -> list[dict]:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    os.environ.update(env)
    factory = registry.model_factory_for(framework, model)
    records = []
    try:
        for repeat in range(repeats):
            for case in load_cases():
                scope = f"{case['id']}#{repeat}"
                if recorder:
                    recorder.begin(scope)
                try:
                    rec = case_record(case, repeat, await run_case(case, model_factory=factory))
                except Exception as exc:  # noqa: BLE001 - recorded, so one bad case never ends the run
                    rec = error_record(case, repeat, exc)
                rec["routing"] = routing
                if recorder:
                    calls = recorder.calls_in_scope(scope)
                    totals = [c["total_tokens"] for c in calls if c["total_tokens"] is not None]
                    rec["gateway_calls"], rec["gateway_tokens"] = len(calls), sum(totals) if totals else None
                records.append(rec)
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return records


async def run_framework(framework: str, model: str, repeats: int, source: str,
                        upstream_url: str, upstream_key: str, out: Path,
                        cap: int | None = None) -> dict:
    from harness_core.gateway import GatewayServer  # needs the `kit` extra; only this command does

    direct = await run_arm(framework, model, repeats, route(upstream_url, upstream_key), "direct")
    with GatewayServer(upstream_url, upstream_key, max_calls_per_scope=cap) as gw:
        env = route(gw.base_url, gw.token)
        via = await run_arm(framework, model, repeats, env, "harness-gateway", gw.recorder)
        result = {"framework": framework, "framework_version": md.version(DISTS[framework]),
                  "model": model, "repeats": repeats, "generated_at": datetime.now(UTC).isoformat(),
                  "source": source, "upstream_identity": gw.upstream.user_agent,
                  "direct": {"cases": direct},
                  "via_gateway": {"cases": via, "gateway": gw.recorder.summary()},
                  "credentials": {"framework_saw_upstream_key": env["LLM_API_KEY"] == upstream_key,
                                  "local_token_differs_from_upstream_key": gw.token != upstream_key}}
    slug = slugify(model)
    arm_path = store.MEASUREMENTS / "gateway_arm" / slug / f"{framework}.json"
    run_path = store.MEASUREMENTS / "models" / slug / "matrix_runs" / f"{framework}.json"
    matrix_run = run_file(framework, model, repeats, source, via, routing="harness-gateway")
    for path, data in ((arm_path, result), (run_path, matrix_run)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
    return result


def load_arms() -> dict[str, dict]:
    base = store.MEASUREMENTS / "gateway_arm"
    return {d.name: {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))}
            for d in sorted(base.glob("*")) if d.is_dir()}


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--model", action="append", default=[])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--framework", nargs="+", choices=sorted(registry.ADAPTERS))
    ap.add_argument("--fake-endpoint", action="store_true")
    ap.add_argument("--max-calls-per-case", type=int, default=12)
    ap.add_argument("--summary-only", action="store_true")


async def run_all(args: argparse.Namespace, emit: Emit = silent) -> None:
    fake = None
    if args.fake_endpoint:
        from harness_core.testing.gateway_upstream import GatewayUpstream
        fake = GatewayUpstream()
        url, key, source, models = fake.base_url, "fake-upstream-key", "fake-endpoint", [FAKE_MODEL]
    else:
        url, key = os.environ["LLM_BASE_URL"].strip(), os.environ["LLM_API_KEY"].strip()
        source, models = "live", args.model
    chosen = args.framework or list(registry.ADAPTERS)
    try:
        for model in models:
            for fw in (f for f in chosen if importable(registry.PACKAGES[f])):
                res = await run_framework(fw, model, args.repeats, source, url, key, store.MEASUREMENTS,
                                          args.max_calls_per_case)
                emit(f"{fw} {model}: direct {sum(r['passed'] for r in res['direct']['cases'])} "
                     f"via gateway {sum(r['passed'] for r in res['via_gateway']['cases'])}")
    finally:
        if fake:
            fake.close()


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    if not args.summary_only:
        if not args.fake_endpoint and not (args.model and os.environ.get("LLM_BASE_URL")
                                           and os.environ.get("LLM_API_KEY")):
            emit("--model and LLM_BASE_URL / LLM_API_KEY are required (see .env.example)", "err")
            return 1
        asyncio.run(run_all(args, emit))
    emit(f"gateway arm -> {store.write('gateway_arm.json', build_gateway_arm(load_arms()))}")
    return 0
