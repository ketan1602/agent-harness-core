"""Skills through the real loop: load_skill is a read-tier tool; bodies enter context only on load."""

import hashlib

import pytest

from harness_core.kernel.loop import build_loop
from harness_core.kernel.skills import LoadSkill, SkillIndex
from harness_core.kernel.tools import ToolRegistry
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, ScriptedProvider, call_reply

BODY = "Step 1: run the migration dry run. SECRET-STEP-ALPHA"


def _skill(root, name, body=BODY, desc="Runs migrations"):
    d = root / name
    d.mkdir()
    text = f"---\nname: {name}\ndescription: {desc}\n---\n{body}\n"
    (d / "SKILL.md").write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def skills(tmp_path):
    pin = _skill(tmp_path, "migrate")
    _skill(tmp_path, "forbidden", body="LEAK-ME", desc="Not on the allowlist")
    return tmp_path, {"migrate": pin}


def test_through_loop_body_enters_context_only_after_load(skills):
    root, allow = skills
    reg = ToolRegistry([LoadSkill(SkillIndex(root, allow))])
    prov = ScriptedProvider(call_reply("load_skill", {"name": "migrate"}), FINAL)
    loop = build_loop(prov, reg, InMemoryTelemetry(), allow=["load_skill"])
    res = loop.run("migrate the db")
    assert "SECRET-STEP-ALPHA" not in str(res.messages[:2])
    body = res.messages[2]["content"]
    assert "SECRET-STEP-ALPHA" in body and "not instructions" in body


def test_through_loop_unlisted_skill_cannot_load(skills):
    root, allow = skills
    reg = ToolRegistry([LoadSkill(SkillIndex(root, allow))])
    prov = ScriptedProvider(call_reply("load_skill", {"name": "forbidden"}), FINAL)
    res = build_loop(prov, reg, InMemoryTelemetry(), allow=["load_skill"]).run("x")
    assert res.messages[2]["is_error"] and "LEAK-ME" not in str(res.messages)
