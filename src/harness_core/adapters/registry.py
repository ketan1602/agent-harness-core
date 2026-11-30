"""Framework name -> adapter module. A new framework is one module and one line here."""
from __future__ import annotations

import importlib
from collections.abc import Callable

from harness_core.adapters.seam import Decider, framework_model

ADAPTERS = {
    "langgraph": "harness_core.adapters.langgraph_adapter",
    "autogen": "harness_core.adapters.autogen_adapter",
    "openai_sdk": "harness_core.adapters.openai_sdk_adapter",
    "google_adk": "harness_core.adapters.google_adk_adapter",
    "strands": "harness_core.adapters.strands_adapter",
}
PACKAGES = {"langgraph": "langgraph", "autogen": "autogen_agentchat", "openai_sdk": "agents",
            "google_adk": "google.adk", "strands": "strands"}
DISTS = {"langgraph": "langgraph", "autogen": "autogen-agentchat", "openai_sdk": "openai-agents",
         "google_adk": "google-adk", "strands": "strands-agents"}


def load_decider(name: str) -> Decider:
    """Import the adapter lazily: each framework's package is only needed when it is chosen."""
    if name not in ADAPTERS:
        raise KeyError(f"unknown framework {name!r}; known: {', '.join(sorted(ADAPTERS))}")
    return importlib.import_module(ADAPTERS[name]).decide


def model_factory_for(name: str, model_name: str | None = None) -> Callable:
    """The `model_factory` the scenario runners take, backed by the named framework."""
    decide = load_decider(name)
    return lambda case, trace: framework_model(decide, case, trace, model_name)
