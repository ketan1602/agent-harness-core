"""A harness-owned model gateway: frameworks talk to it, only it talks to the real endpoint.

Names are resolved lazily so `harness_core.gateway.diagnostics` works without the `kit` extra.
"""
from __future__ import annotations

import importlib

_EXPORTS = {"create_app": "app", "CallRecorder": "recorder", "GatewayServer": "server",
            "Upstream": "upstream"}
__all__ = ["CallRecorder", "GatewayServer", "Upstream", "create_app"]


def __getattr__(name: str):
    if name in _EXPORTS:
        return getattr(importlib.import_module(f"harness_core.gateway.{_EXPORTS[name]}"), name)
    raise AttributeError(name)
