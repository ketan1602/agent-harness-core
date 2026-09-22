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
