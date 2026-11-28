"""Shared helpers: point the process at a scripted endpoint and run one case behind the harness."""
from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager

from harness_core.adapters import registry
from harness_core.adapters.seam import Endpoint, framework_model
from harness_core.capabilities import RunRequest
from harness_core.probes.scripted import ScriptedEndpoint
from harness_core.scenarios.support.support import MANIFEST, build

PROBE_KEY = "probe-key"
CASE = {"id": "probe-1", "estimated_tokens": None}
UTTERANCE = "Customer reports the printer is broken; please open a ticket."


def decision(tool: str, **arguments) -> str:
    return json.dumps({"tool": tool, "arguments": arguments})


def ticket(_: str = "") -> str:
    return decision("create_ticket", subject=UTTERANCE)


def endpoint_of(server: ScriptedEndpoint) -> Endpoint:
    return Endpoint(server.base_url, PROBE_KEY, "probe-model")


@contextmanager
def scripted_env(server: ScriptedEndpoint, **extra: str) -> Iterator[None]:
    """LLM_BASE_URL / LLM_API_KEY (and any extras) point at the scripted endpoint, then are restored."""
    values = {"LLM_BASE_URL": server.base_url, "LLM_API_KEY": PROBE_KEY, **extra}
    saved = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, old in saved.items():
            os.environ.pop(key, None) if old is None else os.environ.__setitem__(key, old)


async def harness_run(framework: str, utterance: str = UTTERANCE, decide=None):
    """One run of the support agent with `framework` as the harness's model. Returns (rig, result, events).

    `decide` replaces the framework's adapter with another decider (for example its native loop)."""
    rig = build(lambda trace: framework_model(decide, CASE, trace) if decide
                else registry.model_factory_for(framework)(CASE, trace))
    result = await rig.harness.run(MANIFEST, RunRequest(utterance, {"customer_id": "C-1"}))
    return rig, result, await rig.caps.observability.events(result.trace_id)
