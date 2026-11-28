"""WriteSkill through the real loop: always approval-gated, pinned, visible, loadable."""

import hashlib

from harness_core.kernel.approvals import InMemoryApprovals, full_call_hash
from harness_core.kernel.contracts import RiskTier, ToolCall
from harness_core.kernel.skills import SkillIndex

from ..loop.helpers import FINAL, call_reply
from .write_rig import ARGS, Rig


def test_tool_is_irreversible_tier_and_not_idempotent(tmp_path):
    tool = Rig(tmp_path, [FINAL]).write
    assert tool.risk is RiskTier.IRREVERSIBLE_WRITE and tool.idempotent is False


def test_nothing_is_written_until_a_human_approves_that_exact_call(tmp_path):
    rig = Rig(tmp_path, [call_reply("write_skill", ARGS), FINAL])
    res = rig.loop.run("write a skill")
    assert res.status == "awaiting_approval" and res.pending.call.name == "write_skill"
    assert list(tmp_path.iterdir()) == [] and rig.index.catalog() == []
    assert rig.loop.resume(res).status == "awaiting_approval"  # still pending: still nothing
    assert list(tmp_path.iterdir()) == []

    done = rig.approve(res)
    assert done.status == "completed"
    skill_md = tmp_path / "release-notes" / "SKILL.md"
    pin = hashlib.sha256(skill_md.read_bytes()).hexdigest()
    assert rig.lock.pins() == {"release-notes": pin}
    assert rig.index.meta("release-notes").pin == pin
    assert (tmp_path / "release-notes" / "references" / "format.md").read_text() == "FORMAT-TEXT"
    assert not any(p.name.startswith(".") for p in tmp_path.iterdir())  # no staging leftovers


def test_written_skill_is_visible_loadable_and_survives_a_restart(tmp_path):
    rig = Rig(tmp_path, [call_reply("write_skill", ARGS), FINAL])
    rig.approve(rig.loop.run("go"))
    assert "release-notes: Drafts release notes" in rig.tools.get("load_skill").description
    assert "WRITTEN-BODY" in rig.tools.get("load_skill").run({"name": "release-notes"}).content
    res = rig.tools.get("read_skill_resource").run(
        {"skill": "release-notes", "path": "scripts/render.py"}
    )
    assert res.content == "print('x')\n"
    reloaded = SkillIndex.from_directory(tmp_path)  # a new process: allow-list from the lock
    assert reloaded.catalog() == rig.index.catalog()


def test_denied_approval_writes_nothing(tmp_path):
    rig = Rig(tmp_path, [call_reply("write_skill", ARGS), FINAL])
    res = rig.approve(rig.loop.run("go"), granted=False)
    assert res.status == "completed" and res.messages[-2]["is_error"]
    assert list(tmp_path.iterdir()) == [] and rig.index.catalog() == []


def test_default_deny_without_a_policy_rule_writes_nothing(tmp_path):
    rig = Rig(tmp_path, [call_reply("write_skill", ARGS), FINAL], allow=["load_skill"])
    res = rig.loop.run("go")
    assert res.status != "awaiting_approval" and list(tmp_path.iterdir()) == []


def test_even_an_allow_rule_cannot_skip_approval(tmp_path):
    rig = Rig(tmp_path, [call_reply("write_skill", ARGS)], allow=["write_skill"])
    assert rig.loop.run("go").status == "awaiting_approval"
    assert list(tmp_path.iterdir()) == []


def test_second_write_without_overwrite_is_refused_and_leaves_skill_intact(tmp_path):
    changed = {**ARGS, "body": "REPLACED"}
    rig = Rig(
        tmp_path, [call_reply("write_skill", ARGS), call_reply("write_skill", changed), FINAL]
    )
    res = rig.approve(rig.loop.run("go"))
    assert res.status == "awaiting_approval"  # the second call needs its own approval
    res = rig.approve(res)
    assert "already exists" in res.messages[-2]["content"] and res.messages[-2]["is_error"]
    assert "WRITTEN-BODY" in (tmp_path / "release-notes" / "SKILL.md").read_text()
    assert rig.lock.pins()["release-notes"] == rig.index.meta("release-notes").pin


def test_overwrite_true_replaces_content_resources_and_pin_behind_its_own_approval(tmp_path):
    changed = {**ARGS, "body": "REPLACED-BODY", "resources": {}, "overwrite": True}
    rig = Rig(
        tmp_path, [call_reply("write_skill", ARGS), call_reply("write_skill", changed), FINAL]
    )
    first = rig.approve(rig.loop.run("go"))
    old_pin = rig.index.meta("release-notes").pin
    assert first.status == "awaiting_approval"
    rig.approve(first)
    new_pin = rig.index.meta("release-notes").pin
    assert new_pin != old_pin and rig.lock.pins() == {"release-notes": new_pin}
    assert "REPLACED-BODY" in rig.index.body("release-notes")
    assert not (tmp_path / "release-notes" / "references").exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_approval_binds_the_overwrite_flag(tmp_path):
    plain = ToolCall(id="1", name="write_skill", arguments=ARGS)
    forced = ToolCall(id="1", name="write_skill", arguments={**ARGS, "overwrite": True})
    ap = InMemoryApprovals()
    req = ap.request("run", plain, "agent")
    ap.decide(req.id, "alice", True)
    assert full_call_hash(plain) != full_call_hash(forced)
    assert ap.consume(req.id, forced) is False
