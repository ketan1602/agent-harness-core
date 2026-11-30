"""ToolRegistry — scope boundary and authority enforcement."""
import pytest

from harness_core.authority import AuthorityViolationError, DecisionAuthority
from harness_core.tools import ToolRegistry


@pytest.fixture
def registry():
    reg = ToolRegistry()

    @reg.register("search", requires=DecisionAuthority.RECOMMEND)
    async def search(query: str) -> str:
        return f"results:{query}"

    @reg.register("delete", requires=DecisionAuthority.DECIDE_WITHIN_SCOPE)
    async def delete(record_id: str) -> bool:
        return True

    return reg


async def test_dispatch_succeeds_with_sufficient_authority(registry):
    result = await registry.dispatch(
        "search", DecisionAuthority.DECIDE_WITHIN_SCOPE, query="hello"
    )
    assert result == "results:hello"


async def test_dispatch_blocks_advise_only_on_recommend_tool(registry):
    with pytest.raises(AuthorityViolationError):
        await registry.dispatch("search", DecisionAuthority.ADVISE_ONLY, query="hello")


async def test_dispatch_blocks_recommend_on_decide_within_scope_tool(registry):
    with pytest.raises(AuthorityViolationError):
        await registry.dispatch("delete", DecisionAuthority.RECOMMEND, record_id="123")


async def test_dispatch_unknown_tool_raises_key_error(registry):
    with pytest.raises(KeyError, match="not registered"):
        await registry.dispatch("unknown_tool", DecisionAuthority.DECIDE_WITHIN_SCOPE)


async def test_allowed_tools_blocks_unregistered_dispatch():
    reg = ToolRegistry(allowed_tools=["search"])

    @reg.register("search")
    async def search(q: str) -> str:
        return q

    @reg.register("delete")
    async def delete(id: str) -> bool:
        return True

    with pytest.raises(PermissionError, match="allowed_tools"):
        await reg.dispatch("delete", DecisionAuthority.DECIDE_WITHIN_SCOPE, id="1")


def test_list_tools_returns_all_registered(registry):
    tools = registry.list_tools()
    names = [t["name"] for t in tools]
    assert "search" in names
    assert "delete" in names


def test_an_empty_allow_list_allows_nothing_and_none_allows_everything():
    async def noop():
        return "ok"

    denied, open_ = ToolRegistry(allowed_tools=[]), ToolRegistry()
    for reg in (denied, open_):
        reg.register("noop")(noop)
    authority = DecisionAuthority.DECIDE_WITHIN_SCOPE
    assert denied.check("noop", authority)["allowed"] is False
    assert open_.check("noop", authority)["allowed"] is True


async def test_a_tool_can_have_an_argument_called_name():
    reg = ToolRegistry()

    @reg.register("label")
    def label(name):
        return f"label:{name}"

    assert await reg.dispatch("label", DecisionAuthority.DECIDE_WITHIN_SCOPE, name="x") == "label:x"


def test_check_reports_each_kind_of_rejection_without_executing():
    calls = []
    reg = ToolRegistry(allowed_tools=["greet"])
    reg.register("greet")(lambda who: calls.append(who))
    reg.register("wipe")(lambda: calls.append("wipe"))
    full = DecisionAuthority.DECIDE_WITHIN_SCOPE
    assert reg.check("greet", full, who="ada")["allowed"] is True
    assert reg.check("nope", full)["reason"].startswith("unknown_tool")
    assert reg.check("wipe", full)["reason"].startswith("tool_not_allowed")
    assert reg.check("greet", full)["reason"].startswith("invalid_arguments")
    assert reg.check("greet", DecisionAuthority.ADVISE_ONLY, who="ada")["reason"].startswith("authority")
    assert calls == []
