"""Agent Skills format conformance: a table of valid and invalid frontmatter."""

import hashlib

import pytest

from harness_core.kernel.skills import SkillError, SkillIndex
from harness_core.kernel.skills.spec import COMPATIBILITY_MAX, DESCRIPTION_MAX, NAME_MAX

from .support import make_skill


def _index(tmp_path, text, dirname="demo"):
    (tmp_path / dirname).mkdir(exist_ok=True)
    (tmp_path / dirname / "SKILL.md").write_text(text)
    return SkillIndex(tmp_path, {dirname: hashlib.sha256(text.encode()).hexdigest()})


def _doc(front, body="b"):
    return f"---\n{front}\n---\n{body}\n"


@pytest.mark.parametrize(
    "dirname",
    ["Demo", "-demo", "demo-", "de--mo", "de_mo", "de mo", "a" * (NAME_MAX + 1), "", "dé"],
)
def test_invalid_names_are_refused_even_before_touching_disk(tmp_path, dirname):
    with pytest.raises(SkillError, match="name"):
        SkillIndex(tmp_path, {dirname: "0" * 64})


@pytest.mark.parametrize(
    ("front", "problem"),
    [
        ("name: other\ndescription: d", "directory name"),
        ("description: d", "directory name"),
        ("name: 123\ndescription: d", "directory name"),
        ("name: demo", "'description'"),
        ("name: demo\ndescription: '   '", "'description'"),
        ("name: demo\ndescription: 7", "'description'"),
        (f"name: demo\ndescription: {'x' * (DESCRIPTION_MAX + 1)}", "1024"),
        (f"name: demo\ndescription: d\ncompatibility: {'x' * (COMPATIBILITY_MAX + 1)}", "500"),
        ("name: demo\ndescription: d\ncompatibility: ''", "'compatibility'"),
        ("name: demo\ndescription: d\nlicense: 5", "'license'"),
        ("name: demo\ndescription: d\nmetadata: [a, b]", "'metadata'"),
        ("name: demo\ndescription: d\nmetadata:\n  version: 1.0", "'metadata'"),
        ("name: demo\ndescription: d\nallowed-tools: [Read, Bash]", "'allowed-tools'"),
        ("name: demo\ndescription: [unclosed", "valid YAML"),
        ("- just\n- a list", "mapping"),
    ],
)
def test_malformed_skill_is_a_loud_error_naming_the_skill(tmp_path, front, problem):
    with pytest.raises(SkillError, match="demo") as err:
        _index(tmp_path, _doc(front))
    assert problem in str(err.value)


def test_missing_frontmatter_is_loud(tmp_path):
    with pytest.raises(SkillError, match="'demo'.*frontmatter"):
        _index(tmp_path, "no frontmatter\n")


def test_boundary_lengths_are_accepted(tmp_path):
    name = "a" * NAME_MAX
    front = f"name: {name}\ndescription: {'x' * DESCRIPTION_MAX}\ncompatibility: {'y' * 500}"
    meta = _index(tmp_path, _doc(front), name).meta(name)
    assert len(meta.description) == DESCRIPTION_MAX and len(meta.compatibility) == 500


def test_optional_fields_are_parsed_and_exposed(tmp_path):
    front = (
        "name: demo\ndescription: d\nlicense: Apache-2.0\ncompatibility: needs git\n"
        'metadata:\n  author: org\n  version: "1.0"\n'
        "allowed-tools: Bash(git:*) Bash(git commit:*) Read"
    )
    meta = _index(tmp_path, _doc(front)).meta("demo")
    assert meta.license == "Apache-2.0" and meta.compatibility == "needs git"
    assert dict(meta.metadata) == {"author": "org", "version": "1.0"}
    assert meta.allowed_tools == ("Bash(git:*)", "Bash(git commit:*)", "Read")


def test_optional_fields_default_to_empty(tmp_path):
    root = tmp_path
    meta = SkillIndex(root, {"demo": make_skill(root, "demo")}).meta("demo")
    assert (meta.license, meta.compatibility, dict(meta.metadata), meta.allowed_tools) == (
        None,
        None,
        {},
        (),
    )


def test_unknown_frontmatter_key_is_tolerated(tmp_path):
    assert _index(tmp_path, _doc("name: demo\ndescription: d\nfuture-field: 1")).catalog()


def test_error_for_one_bad_skill_is_not_silently_skipped(tmp_path):
    good = make_skill(tmp_path, "good")
    (tmp_path / "bad").mkdir()
    text = _doc("name: bad")
    (tmp_path / "bad" / "SKILL.md").write_text(text)
    allow = {"good": good, "bad": hashlib.sha256(text.encode()).hexdigest()}
    with pytest.raises(SkillError, match="bad"):
        SkillIndex(tmp_path, allow)
