"""The `gateway-ua` command: which User-Agent values does the configured gateway accept?

A diagnostic, not a workaround: it sends one tiny request per client identity and records only the
HTTP status. Nothing in an experiment changes how a framework identifies itself.
"""
from __future__ import annotations

import argparse
import os
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx

from harness_core.measure import store
from harness_core.measure._emit import Emit, silent
from harness_core.scenarios.support.llm import config_error, model_id

DESCRIPTION = "Probe which User-Agent values the configured gateway accepts (writes gateway_user_agent.json)."
CLIENTS = {
    "httpx default": None,
    "OpenAI Agents SDK": "Agents/Python 0.24.0",
    "requests": "python-requests/2.31",
    "curl": "curl/8.0",
    "OpenAI Python client": "OpenAI/Python 2.0",
    "AsyncOpenAI Python client": "AsyncOpenAI/Python 2.0",
}
BODY = {"messages": [{"role": "user", "content": "say ok"}], "max_tokens": 20}


def probe(base: str, key: str, model: str) -> dict:
    results = {}
    for label, agent in CLIENTS.items():
        headers = {"Authorization": f"Bearer {key}", **({"User-Agent": agent} if agent else {})}
        status = httpx.post(f"{base}/chat/completions", headers=headers,
                            json={"model": model, **BODY}, timeout=60).status_code
        results[label] = {"user_agent": agent or "(library default)", "status": status}
    return results


def add_arguments(ap: argparse.ArgumentParser) -> None:
    """The diagnostic takes no flags."""


def run(args: argparse.Namespace, emit: Emit = silent) -> int:
    if error := config_error():
        emit(error, "err")
        return 1
    base, key = os.environ["LLM_BASE_URL"].strip(), os.environ["LLM_API_KEY"].strip()
    results = probe(base, key, model_id())
    store.write("gateway_user_agent.json", {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "gateway_host": urlparse(base).netloc, "model": model_id(), "results": results,
        "note": "Same key, same body, only the User-Agent header differs. 401 means rejected."})
    for label, row in results.items():
        emit(f"{label:28} {row['status']}")
    return 0
