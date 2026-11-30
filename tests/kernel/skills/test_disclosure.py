"""The three disclosure levels: catalogue, body on activation, resources on demand."""

import pytest
import structlog

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.skills import LoadSkill, ReadSkillResource, SkillIndex
from harness_core.kernel.skills.index import RECOMMENDED_BODY_LINES
from harness_core.kernel.skills.resources import deep_references

from .support import make_skill

BODY = "See [guide](references/guide.md) and run scripts/run.sh. BODY-MARKER"
FILES = {"references/guide.md": "GUIDE-MARKER", "scripts/run.sh": "echo SCRIPT-MARKER\n"}


@pytest.fixture
def idx(tmp_path):
    pin = make_skill(tmp_path, "demo", body=BODY, desc="Demo skill. Use for demos.", files=FILES)
    return SkillIndex(tmp_path, {"demo": pin})


def test_level1_holds_and_renders_only_name_and_description(idx):
    assert idx.catalog() == [("demo", "Demo skill. Use for demos.")]
    rendered = idx.render_catalogue(500)
    assert rendered == "- demo: Demo skill. Use for demos."
    tool = LoadSkill(idx)
    assert "BODY-MARKER" not in str(tool.spec()) and "GUIDE-MARKER" not in str(tool.spec())
    assert not hasattr(idx.meta("demo"), "body")


def test_level2_body_only_on_load_and_resources_not_inlined(idx):
    out = LoadSkill(idx).run({"name": "demo"}).content
    assert "BODY-MARKER" in out and "GUIDE-MARKER" not in out and "SCRIPT-MARKER" not in out


def test_level3_resource_only_on_request(idx):
    tool = ReadSkillResource(idx)
    assert tool.risk is RiskTier.READ
    assert tool.run({"skill": "demo", "path": "references/guide.md"}).content == "GUIDE-MARKER"
    assert "SCRIPT-MARKER" in tool.run({"skill": "demo", "path": "scripts/run.sh"}).content


def test_catalogue_is_bounded_by_budget_and_names_every_skill_when_it_can(tmp_path):
    allow = {
        f"skill-{i:02d}": make_skill(tmp_path, f"skill-{i:02d}", desc="d " * 300) for i in range(30)
    }
    idx = SkillIndex(tmp_path, allow)
    for budget in (100, 600, 2000, 4000):
        assert len(idx.render_catalogue(budget)) <= budget
    full = idx.render_catalogue(4000)
    assert all(f"skill-{i:02d}" in full for i in range(30))
    assert "more skills omitted" in idx.render_catalogue(600)
    assert idx.render_catalogue(600).count("\n") < 30


def test_load_skill_description_is_bounded_and_sees_new_skills(tmp_path):
    idx = SkillIndex(tmp_path, {})
    tool = LoadSkill(idx, catalogue_chars=300)
    assert "No skills are available" in tool.description
    idx.register("late", make_skill(tmp_path, "late", desc="Added after construction"))
    assert "late: Added after construction" in tool.description


def test_one_level_deep_rule(idx, tmp_path):
    assert deep_references("a references/x.md b scripts/y.py c") == []
    assert deep_references("see references/a/b.md and assets/c/d/e.png") == [
        "references/a/b.md",
        "assets/c/d/e.png",
    ]
    nested = make_skill(tmp_path, "deep", files={"references/sub/x.md": "NESTED"})
    tool = ReadSkillResource(SkillIndex(tmp_path, {"deep": nested}))
    assert tool.run({"skill": "deep", "path": "references/sub/x.md"}).failed
    assert tool.run({"skill": "deep", "path": "SKILL.md"}).failed  # not a resource directory
    assert tool.run({"skill": "deep", "path": "x.md"}).failed


def test_oversize_body_warns_but_still_loads(tmp_path):
    big = "\n".join(f"line {i}" for i in range(RECOMMENDED_BODY_LINES + 50))
    idx = SkillIndex(tmp_path, {"big": make_skill(tmp_path, "big", body=big)})
    with structlog.testing.capture_logs() as logs:
        body = LoadSkill(idx).run({"name": "big"}).content
    assert "line 0" in body
    warn = [e for e in logs if e["event"] == "skill_body_over_recommended_size"]
    assert warn and warn[0]["skill"] == "big" and "line 0" not in str(warn)


def test_deep_reference_in_body_warns(tmp_path):
    pin = make_skill(tmp_path, "chain", body="see references/a/b.md")
    with structlog.testing.capture_logs() as logs:
        SkillIndex(tmp_path, {"chain": pin}).body("chain")
    assert any(e["event"] == "skill_deep_file_reference" for e in logs)
