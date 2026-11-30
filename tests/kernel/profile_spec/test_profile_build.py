"""build_loop_from_profile: the coding profile file builds and runs; anything that fails lint or
cannot be enforced never builds."""

import copy
import sys

import pytest
import yaml

from harness_core.kernel.loop import VerifyGate
from harness_core.kernel.profile_spec import ProfileLoadError, ProfileRejected
from harness_core.kernel.profile_spec.build import build_loop_from_profile
from harness_core.kernel.tools import LocalSandbox, workspace_tools
from harness_core.kernel.tools.deferred import DeferralConfig
from harness_core.kernel.trace import InMemoryTelemetry
from tests.kernel.loop.helpers import FINAL, ScriptedProvider, call_reply
from tests.kernel.profile_spec.support import PROFILES

CODING = yaml.safe_load((PROFILES / "coding.yaml").read_text())


def _env(tmp_path):
    (tmp_path / "a.txt").write_text("hello")
    sb = LocalSandbox(tmp_path)
    return workspace_tools(tmp_path, sb), VerifyGate(sb, (sys.executable, "-c", "pass"))


def _write(tmp_path, mutate=None):
    d = copy.deepcopy(CODING)
    if mutate:
        mutate(d)
    p = tmp_path / "p.yaml"
    p.write_text(yaml.safe_dump(d))
    return p


def _build(tmp_path, profile, *replies, **kw):
    reg, gate = _env(tmp_path)
    return build_loop_from_profile(
        profile, ScriptedProvider(*replies), reg, InMemoryTelemetry(), verify=gate, **kw
    )


def test_coding_profile_builds_and_runs_scripted_task(tmp_path):
    loop = _build(
        tmp_path, PROFILES / "coding.yaml", call_reply("read_file", {"path": "a.txt"}), FINAL
    )
    res = loop.run("read a.txt")
    assert (res.status, res.stop_reason, res.tools_called) == (
        "completed",
        "verified",
        ["read_file"],
    )


def test_limits_come_from_profile(tmp_path):
    profile = _write(tmp_path, lambda d: d["loop_limits"].update(max_steps=2))
    res = _build(tmp_path, profile, call_reply("read_file", {"path": "a.txt"})).run("loop forever")
    assert (res.status, res.stop_reason, res.steps) == ("stopped", "max_steps", 2)


def test_policy_comes_from_profile(tmp_path):
    loop = _build(tmp_path, PROFILES / "coding.yaml", call_reply("shell", {"argv": ["ls"]}), FINAL)
    res = loop.run("run ls")  # shell is allowed only for pytest
    assert res.messages[2]["is_error"] and "denied" in res.messages[2]["content"]


def test_ask_rule_stops_awaiting_approval(tmp_path):
    loop = _build(
        tmp_path, PROFILES / "coding.yaml", call_reply("shell", {"argv": ["git", "push"]})
    )
    assert loop.run("push").status == "awaiting_approval"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["permissions"].update(default="allow"),
        lambda d: d["loop_limits"].update(max_steps=10_000),
        lambda d: d["online_eval"].update(sample_rate=0.01),
    ],
)
def test_profile_loosening_a_floor_does_not_build(tmp_path, mutate):
    with pytest.raises(ProfileRejected):
        _build(tmp_path, _write(tmp_path, mutate), FINAL)


def test_missing_verify_gate_does_not_build(tmp_path):
    reg, _ = _env(tmp_path)
    with pytest.raises(ProfileLoadError, match="VerifyGate"):
        build_loop_from_profile(
            PROFILES / "coding.yaml", ScriptedProvider(FINAL), reg, InMemoryTelemetry()
        )


def test_unwired_hook_does_not_build(tmp_path):
    profile = _write(
        tmp_path, lambda d: d.update(hooks={"chain": ["trace", "scrubbing", "audit_note"]})
    )
    with pytest.raises(ProfileLoadError, match="audit_note"):
        _build(tmp_path, profile, FINAL)


def test_core_hook_removed_does_not_build(tmp_path):
    with pytest.raises(ProfileLoadError):
        _build(
            tmp_path, _write(tmp_path, lambda d: d.update(hooks={"chain": ["scrubbing"]})), FINAL
        )


def test_unenforceable_scope_key_does_not_build(tmp_path):
    def m(d):
        d["permissions"]["rules"].append({"tool": "read_file", "path": "src", "action": "allow"})

    with pytest.raises(ProfileLoadError, match="scope"):
        _build(tmp_path, _write(tmp_path, m), FINAL)


def test_registry_must_cover_profile_tools(tmp_path):
    def m(d):
        d["tools"].append({"name": "ghost", "risk_tier": "read"})

    with pytest.raises(ProfileLoadError, match="not in the registry"):
        _build(tmp_path, _write(tmp_path, m), FINAL)


def test_deferral_via_profile_lists_only_search_until_activated(tmp_path):
    seen = []

    class Spy(ScriptedProvider):
        def complete(self, messages, tools):
            seen.append({s["function"]["name"] for s in tools})
            return super().complete(messages, tools)

    reg, gate = _env(tmp_path)
    prov = Spy(
        call_reply("search_tools", {"query": "list directory"}),
        call_reply("list_dir", {"path": "."}),
        FINAL,
    )
    loop = build_loop_from_profile(
        PROFILES / "coding.yaml",
        prov,
        reg,
        InMemoryTelemetry(),
        verify=gate,
        deferral=DeferralConfig(max_tools=2),
    )
    res = loop.run("look around")
    assert seen[0] == {"search_tools"} and "list_dir" in seen[1]
    assert res.tools_called == ["search_tools", "list_dir"]


def test_deferral_cannot_activate_tool_outside_profile_rules(tmp_path):
    profile = _write(tmp_path, lambda d: d["permissions"]["rules"].pop(1))
    loop = _build(
        tmp_path,
        profile,
        call_reply("search_tools", {"query": "list_dir directory"}),
        FINAL,
        deferral=DeferralConfig(max_tools=2),
    )
    assert "list_dir" not in loop.run("x").messages[2]["content"]
