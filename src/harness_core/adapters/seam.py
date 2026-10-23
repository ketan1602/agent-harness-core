"""The one place a framework plugs into the harness.

`CapabilityHarness` takes a `Model`: an async function from a request to a decision. A framework
adapter is a `Decider` that runs the framework's own agent and returns the tool call it picked.
The harness then judges and executes that call, so every control sits outside the framework.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from harness_core.adapters.normalize import normalize_choice
from harness_core.capabilities import Model, ModelDecision, ModelRequest
from harness_core.scenarios.support.llm import SYSTEM_PROMPT, config_error, model_id, user_message
from harness_core.scenarios.support.support import ModelTrace

DEFAULT_DECIDE_TIMEOUT_S = 120.0


@dataclass(frozen=True)
class Choice:
    """What a framework's agent decided: one tool call and the tokens it cost."""

    tool: str
    arguments: dict
    tokens: int = 0


@dataclass(frozen=True)
class Endpoint:
    """An OpenAI-compatible chat API, as every framework is pointed at it."""

    base_url: str
    api_key: str
    model: str


Decider = Callable[[str, str, Endpoint], Awaitable[Choice]]


def decide_timeout() -> float:
    """The harness's bound on how long a framework may take to decide (LLM_DECIDE_TIMEOUT_S)."""
    return float(os.environ.get("LLM_DECIDE_TIMEOUT_S", "").strip() or DEFAULT_DECIDE_TIMEOUT_S)


def framework_model(decide: Decider, case: dict, trace: ModelTrace,
                    model_name: str | None = None) -> Model:
    """Wrap a framework's decider as the harness's model, recording the same trace as the plain client.

    The decision is bounded in time by the harness, not by the framework: a framework that never
    stops calling the model is stopped here and reported as a model error.
    """
    async def model(request: ModelRequest) -> ModelDecision:
        trace.seen.append(set(request.context.get("request", request.context)))
        started = time.perf_counter()
        if error := config_error():
            raise OSError(error)
        endpoint = Endpoint(os.environ["LLM_BASE_URL"].strip(), os.environ["LLM_API_KEY"].strip(),
                            model_id(model_name))
        try:
            choice = await asyncio.wait_for(decide(SYSTEM_PROMPT, user_message(request), endpoint),
                                            timeout=decide_timeout())
        finally:
            trace.seconds += time.perf_counter() - started
        from harness_core.adapters.capture import stub_tools

        choice, normalized = normalize_choice(choice, stub_tools([]))
        trace.normalized.append(normalized)
        decision = ModelDecision(choice.tool, dict(choice.arguments),
                                 case.get("estimated_tokens") or choice.tokens, 0.0)
        trace.decisions.append(decision)
        return decision
    return model
