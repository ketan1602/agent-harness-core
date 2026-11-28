import pytest

from harness_core.engine.testkit import FakeClock, InMemoryStore
from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.loop import AllowRulesPolicy

from .support import FINAL, ByStepProvider, CountingTool, Tools, make_env, reply


@pytest.fixture
def pay_tool():
    return CountingTool("pay", RiskTier.IRREVERSIBLE_WRITE, idempotent=False)


@pytest.fixture
def approval_env(pay_tool):
    """A run that must ask before `pay`, then finishes."""
    provider = lambda: ByStepProvider(reply("pay", {"invoice": 4711}), FINAL)
    policy = AllowRulesPolicy(allow=[], ask=["pay"])
    return make_env(InMemoryStore(), FakeClock(), provider, Tools(pay_tool), policy, timeout_s=60)


@pytest.fixture
def simple_env():
    tool = CountingTool("echo")
    provider = lambda: ByStepProvider(reply("echo", {"n": 1}), FINAL)
    env = make_env(InMemoryStore(), FakeClock(), provider, Tools(tool))
    env.tool = tool
    return env
