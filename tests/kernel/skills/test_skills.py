"""Skills: progressive disclosure, allowlist + pin, load_skill as a read-tier tool."""

import hashlib

import pytest

from harness_core.kernel.contracts import RiskTier
from harness_core.kernel.skills import LoadSkill, SkillError, SkillIndex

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


def test_index_holds_only_allowlisted_names_and_descriptions(skills):
    root, allow = skills
    idx = SkillIndex(root, allow)
    assert idx.catalog() == [("migrate", "Runs migrations")]


def test_body_not_in_specs_until_requested(skills):
    root, allow = skills
    tool = LoadSkill(SkillIndex(root, allow))
    spec = str(tool.spec())
    assert tool.risk is RiskTier.READ
    assert "Runs migrations" in spec and "SECRET-STEP-ALPHA" not in spec
    assert "forbidden" not in spec
    assert "SECRET-STEP-ALPHA" in tool.run({"name": "migrate"}).content


def test_unlisted_skill_refused_even_if_on_disk(skills):
    root, allow = skills
    res = LoadSkill(SkillIndex(root, allow)).run({"name": "forbidden"})
    assert res.failed and "LEAK-ME" not in str(res)


def test_path_traversal_name_refused(skills):
    root, allow = skills
    assert LoadSkill(SkillIndex(root, allow)).run({"name": "../migrate"}).failed


def test_pin_mismatch_fails_loudly_at_startup_and_at_load(skills):
    root, allow = skills
    with pytest.raises(SkillError, match="pinned"):
        SkillIndex(root, {"migrate": "0" * 64})
    idx = SkillIndex(root, allow)
    (root / "migrate" / "SKILL.md").write_text(
        "---\nname: migrate\ndescription: x\n---\ntampered\n"
    )
    with pytest.raises(SkillError, match="pinned"):
        idx.body("migrate")


def test_missing_skill_and_bad_frontmatter_fail(tmp_path):
    with pytest.raises(SkillError):
        SkillIndex(tmp_path, {"ghost": "0" * 64})
    (tmp_path / "bad").mkdir()
    text = "no frontmatter"
    (tmp_path / "bad" / "SKILL.md").write_text(text)
    with pytest.raises(SkillError):
        SkillIndex(tmp_path, {"bad": hashlib.sha256(text.encode()).hexdigest()})


def test_no_skills_available_description(tmp_path):
    assert "No skills are available" in LoadSkill(SkillIndex(tmp_path, {})).description
