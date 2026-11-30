"""The coding profile: registry, policy (shell allow/ask lists, deny-paths), limits, file parity."""

import pytest

from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.loop import Limits
from harness_core.kernel.profile_spec import load_profile
from harness_core.kernel.profiles import PROFILES, coding_loop, coding_policy
from harness_core.kernel.profiles.coding import DEFAULT_LIMITS
from harness_core.kernel.tools import UnsafeLocalSandbox, workspace_tools
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import ScriptedProvider, call_reply
from tests.kernel.profile_spec.support import PROFILES as PROFILE_FILES


def _call(name, **args):
    return ToolCall(id="c", name=name, arguments=args)


def test_registry_maps_coding_to_its_factory():
    assert PROFILES["coding"] is coding_loop


@pytest.mark.parametrize(
    ("call", "risk", "want"),
    [
        (_call("read_file", path="src/a.py"), "read", "allow"),
        (
            _call("edit_file", path="src/a.py", old_string="a", new_string="b"),
            "reversible_write",
            "allow",
        ),
        (_call("write_file", path=".env", content="x"), "reversible_write", "deny"),
        (_call("write_file", path=".env.local", content="x"), "reversible_write", "deny"),
        (
            _call("edit_file", path=".git/config", old_string="a", new_string="b"),
            "reversible_write",
            "deny",
        ),
        (_call("read_file", path="../outside"), "read", "deny"),
        (_call("shell", argv=["python", "-m", "pytest", "-q"]), "reversible_write", "allow"),
        (_call("shell", argv=["rm", "-rf", "src"]), "irreversible_write", "ask"),
        (_call("shell", argv=["git", "push"]), "irreversible_write", "ask"),
        (_call("shell", argv=["bash", "-c", "ls"]), "reversible_write", "deny"),
        (_call("mcp__deploy", x=1), "irreversible_write", "deny"),
    ],
)
def test_coding_policy(tmp_path, call, risk, want):
    assert coding_policy(tmp_path).decide(call, RiskTier(risk)) == want


def test_coding_profile_file_matches_code(tmp_path):
    p = load_profile(PROFILE_FILES / "coding.yaml")
    specs = workspace_tools(tmp_path, UnsafeLocalSandbox(tmp_path)).specs()
    assert set(p.tools_by_name()) == {s["function"]["name"] for s in specs}
    assert (p.loop_limits.max_steps, p.model.cost_cap_usd, p.loop_limits.wall_clock_min * 60) == (
        DEFAULT_LIMITS.max_steps,
        DEFAULT_LIMITS.max_cost,
        DEFAULT_LIMITS.max_wall_seconds,
    )


def test_profile_limits_are_applied(tmp_path):
    (tmp_path / "f.txt").write_text("x")
    loop = coding_loop(
        ScriptedProvider(call_reply("list_dir", {"path": "."})),
        tmp_path,
        UnsafeLocalSandbox(tmp_path),
        InMemoryTelemetry(),
        ["true"],
        limits=Limits(max_steps=2),
    )
    assert loop.run("t").stop_reason in ("max_steps", "stuck_abort")
