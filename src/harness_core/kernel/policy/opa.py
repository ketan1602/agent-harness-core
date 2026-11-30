"""Optional OPA-over-HTTP policy adapter (Rego in policy/rego/). Fails closed.

Any error, timeout or unexpected answer is deny. The OPA data API is queried with
{"input": {tool, arguments, risk, rules?, resolved_paths?}} and must answer
{"result": "allow" | "ask" | "deny"}. httpx is imported lazily so the package never needs it
unless this adapter is actually constructed.
"""

from __future__ import annotations

import importlib
import os
from typing import Any

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.policy.decide import RuleSet
from harness_core.kernel.policy.resolve import resolve_paths
from harness_core.kernel.protocols import Decision
from harness_core.logger import get_logger

log = get_logger(__name__)
URL_ENV = "HARNESS_OPA_URL"


def _httpx() -> Any:
    try:
        return importlib.import_module("httpx")
    except ImportError as exc:
        raise ImportError("the OPA policy adapter needs httpx (pip install httpx)") from exc


def rules_input(rules: RuleSet) -> dict:
    """JSON form of a RuleSet for the Rego policy. root is sent resolved, as decide() resolves it."""

    def rule(r):
        prefix = None if r.argv_prefix is None else list(r.argv_prefix)
        return {"tool": r.tool, "argv_prefix": prefix}

    out = {
        "allow": [rule(r) for r in rules.allow],
        "ask": [rule(r) for r in rules.ask],
        "deny": [rule(r) for r in rules.deny],
        "deny_paths": list(rules.deny_paths),
    }
    if rules.root is not None:
        out["root"] = str(rules.root.resolve())
    return out


class OpaPolicy:
    def __init__(
        self,
        url: str,
        client: Any | None = None,
        timeout: float = 2.0,
        rules: RuleSet | None = None,
    ) -> None:
        if not url:
            raise ValueError(f"OPA url is required (set {URL_ENV})")
        self._httpx = _httpx()
        self._url, self._timeout = url, timeout
        self._client = client or self._httpx.Client()
        self._rules = rules_input(rules) if rules is not None else None
        self._root = rules.root.resolve() if rules is not None and rules.root is not None else None

    @classmethod
    def from_env(cls, client: Any | None = None, timeout: float = 2.0) -> OpaPolicy:
        url = os.environ.get(URL_ENV, "")
        if not url:
            raise ValueError(f"{URL_ENV} must be set to use the OPA policy adapter")
        return cls(url, client, timeout)

    def decide(self, call: ToolCall, risk: RiskTier) -> Decision:
        body: dict[str, Any] = {
            "input": {"tool": call.name, "arguments": call.arguments, "risk": risk.value}
        }
        if self._rules is not None:
            body["input"]["rules"] = self._rules
        if self._root is not None:
            body["input"]["resolved_paths"] = resolve_paths(self._root, call.arguments)
        try:
            resp = self._client.post(self._url, json=body, timeout=self._timeout)
            resp.raise_for_status()
            answer = resp.json().get("result")
        except (self._httpx.HTTPError, ValueError, AttributeError) as exc:
            log.warning(
                "opa_unavailable_fail_closed", error_type=type(exc).__name__, tool=call.name
            )
            return "deny"
        return answer if answer in ("allow", "ask") else "deny"
