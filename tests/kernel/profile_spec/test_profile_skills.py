"""A profile's skills section parses and feeds the skill index (allowlist + pin)."""

import hashlib

import pytest
import yaml

from harness_core.kernel.profile_spec import parse_profile
from harness_core.kernel.skills import SkillIndex
from tests.kernel.profile_spec.support import PROFILES


def _skill(root, name, body, desc):
    d = root / name
    d.mkdir()
    text = f"---\nname: {name}\ndescription: {desc}\n---\n{body}\n"
    (d / "SKILL.md").write_text(text)
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def skills(tmp_path):
    pin = _skill(tmp_path, "migrate", "Step 1: run the migration dry run.", "Runs migrations")
    _skill(tmp_path, "forbidden", "LEAK-ME", "Not on the allowlist")
    return tmp_path, {"migrate": pin}


def test_profile_skills_section_parses_and_feeds_index(skills, tmp_path_factory):
    root, allow = skills
    d = yaml.safe_load((PROFILES / "coding.yaml").read_text())
    d["skills"] = {"allow": allow}
    f = tmp_path_factory.mktemp("p") / "p.yaml"
    f.write_text(yaml.safe_dump(d))
    assert SkillIndex(root, parse_profile(f).skills.allow).catalog()[0][0] == "migrate"
