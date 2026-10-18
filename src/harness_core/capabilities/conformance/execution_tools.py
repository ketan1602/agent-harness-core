"""Checks for Execution and Tools."""
from __future__ import annotations

from harness_core.capabilities.conformance.helpers import APIConnectionError, Flaky, expect_raises
from harness_core.capabilities.conformance.kit import check


@check("execution")
async def check_returns_output_and_attempts(make):
    assert await make(Flaky()).execute({}) == {"output": "ok", "attempts": 1}


@check("execution")
async def check_recovers_from_transient_errors(make):
    assert await make(Flaky(failures=2)).execute({}) == {"output": "ok", "attempts": 3}


@check("execution")
async def check_gives_up_after_max_attempts(make):
    handler = Flaky(failures=99)
    await expect_raises(APIConnectionError, make(handler).execute({}))
    assert handler.calls == 3


@check("execution")
async def check_permanent_errors_are_not_retried(make):
    handler = Flaky(failures=99, error=ValueError)
    await expect_raises(ValueError, make(handler).execute({}))
    assert handler.calls == 1


def _tools(make, grants):
    calls: list[str] = []
    tools = make(grants)
    tools.register("greet", lambda who: calls.append(who) or f"hi {who}", ("who",))
    tools.register("wipe", lambda: calls.append("wipe") or "wiped")
    return tools, calls


@check("tools")
async def check_granted_tool_runs(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    assert await tools.invoke("greet", {"who": "ada"}, "agent") == "hi ada"


@check("tools")
async def check_argument_named_name_is_dispatched(make):
    tools = make({"agent": {"label"}})
    tools.register("label", lambda name: f"label:{name}", ("name",))
    assert await tools.invoke("label", {"name": "x"}, "agent") == "label:x"


@check("tools")
async def check_unknown_tool_rejected(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    await expect_raises(KeyError, tools.invoke("nope", {}, "agent"))


@check("tools")
async def check_tool_outside_grants_rejected(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    await expect_raises(PermissionError, tools.invoke("wipe", {}, "agent"))
    assert "wipe" not in calls


@check("tools")
async def check_ungranted_identity_rejected(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    await expect_raises(PermissionError, tools.invoke("wipe", {}, "stranger"))
    assert "wipe" not in calls


@check("tools")
async def check_invalid_arguments_rejected_before_side_effect(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    await expect_raises((ValueError, TypeError), tools.invoke("greet", {}, "agent"))
    assert calls == []


@check("tools")
async def check_check_allows_a_granted_valid_call(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    assert (await tools.check("greet", {"who": "ada"}, "agent"))["allowed"] is True


@check("tools")
async def check_check_rejects_an_unknown_tool(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    verdict = await tools.check("nope", {}, "agent")
    assert verdict["allowed"] is False and verdict["reason"].startswith("unknown_tool")


@check("tools")
async def check_check_rejects_a_tool_outside_the_grants(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    verdict = await tools.check("wipe", {}, "agent")
    assert verdict["allowed"] is False and verdict["reason"].startswith("tool_not_allowed")


@check("tools")
async def check_check_rejects_an_ungranted_identity(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    assert (await tools.check("wipe", {}, "stranger"))["allowed"] is False


@check("tools")
async def check_check_rejects_invalid_arguments(make):
    tools, _ = _tools(make, {"agent": {"greet"}})
    verdict = await tools.check("greet", {}, "agent")
    assert verdict["allowed"] is False and verdict["reason"].startswith("invalid_arguments")


@check("tools")
async def check_check_rejects_unexpected_arguments(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    verdict = await tools.check("greet", {"who": "ada", "note": "extra"}, "agent")
    assert verdict["allowed"] is False and verdict["reason"].startswith("invalid_arguments")
    assert calls == []


@check("tools")
async def check_unexpected_arguments_rejected_before_side_effect(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    await expect_raises((ValueError, TypeError), tools.invoke("greet", {"who": "a", "n": 1}, "agent"))
    assert calls == []


@check("tools")
async def check_check_has_no_side_effects(make):
    tools, calls = _tools(make, {"agent": {"greet"}})
    await tools.check("greet", {"who": "ada"}, "agent")
    assert calls == []
