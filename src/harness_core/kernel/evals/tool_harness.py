"""Tool contract harness: one case per (server, tool) in `risk`, with checks generated from the
`tools`, `risk` and `args` catalog data (static, read-only; no tool is called).

Checks are a dispatch table. Live checks (idempotency, error shape, timeout, budget) need a tool
runner and are not built. Suites are generated, never loaded from YAML."""

from __future__ import annotations

from collections.abc import Callable

from harness_core.kernel.evals.case import Case, Suite
from harness_core.kernel.evals.ports import Target
from harness_core.kernel.evals.result import CaseResult

# {"tools": tools["tools"], "risk": risk["risk"], "args": args["args"]}
Catalog = dict


def _conditions(entry: dict) -> list[dict]:
    return [*entry.get("class_when", []), *entry.get("direct_when", [])]


def _classes_defined(cat: Catalog, server: str, tool: str) -> list[str]:
    entry, known = cat["risk"]["tools"][server][tool], cat["risk"]["classes"]
    used = [
        *entry.get("classes", []),
        *(c for w in entry.get("class_when", []) for c in w.get("classes", [])),
    ]
    return [
        f"risk class '{c}' is not defined in risk.classes" for c in sorted(set(used) - set(known))
    ]


def _classified(cat: Catalog, server: str, tool: str) -> list[str]:
    entry = cat["risk"]["tools"][server][tool]
    return [] if entry.get("classes") or entry.get("class_when") else ["tool has no risk classes"]


def _args_typed(cat: Catalog, server: str, tool: str) -> list[str]:
    kinds = cat["args"]["kinds"]
    names = {w["arg"] for w in _conditions(cat["risk"]["tools"][server][tool]) if "arg" in w}
    return [
        f"policy condition uses arg '{a}' with no kind in args.kinds"
        for a in sorted(names - set(kinds))
    ]


CHECKS: dict[str, Callable[[Catalog, str, str], list[str]]] = {
    "classes_defined": _classes_defined,
    "classified": _classified,
    "args_typed": _args_typed,
}


def suite_from_catalog(cat: Catalog) -> Suite:
    cases = tuple(
        Case(
            f"{server}-{tool}".replace("_", "-"), "tool contract", {"server": server, "tool": tool}
        )
        for server, tools in cat["risk"]["tools"].items()
        for tool in tools
    )
    return Suite("tool-contracts", cases)


def high_risk_gaps(cat: Catalog) -> list[str]:
    """Tools given the high-risk role in `tools` that `risk` does not classify.

    They are outside the case list, so they are checked here."""
    return [
        f"{s}.{t}"
        for s, tools in cat["tools"]["tool_roles"].items()
        for t, r in tools.items()
        if r == "high-risk" and t not in cat["risk"]["tools"].get(s, {})
    ]


class ToolContractHarness:
    name = "tool_contract"

    def __init__(self, catalog: Catalog) -> None:
        self._cat = catalog

    def run(self, suite: Suite, target: Target, trace_id: str) -> list[CaseResult]:
        out = []
        for case in suite.cases:
            server, tool = case.expect["server"], case.expect["tool"]
            failed = {k: r for k, check in CHECKS.items() if (r := check(self._cat, server, tool))}
            evidence = {"server": server, "tool": tool, "failures": failed}
            out.append(
                CaseResult(
                    self.name,
                    case.id,
                    target.agent_id,
                    target.agent_version,
                    target.model,
                    "fail" if failed else "pass",
                    evidence,
                )
            )
        return out
