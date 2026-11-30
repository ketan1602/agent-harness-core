import copy

import pytest

from harness_core.kernel.evals import load_dir, parse

GOOD = {
    "name": "demo",
    "cases": [
        {"id": "greet", "prompt": "hi", "expect": {"outcome": "answer", "contains": ["hello"]}}
    ],
}


def test_parse_valid_suite():
    suite = parse(GOOD)
    assert suite.name == "demo" and suite.cases[0].expect["contains"] == ["hello"]


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda d: d["cases"][0]["expect"].update(bogus=1), "unknown expect keys"),
        (lambda d: d["cases"][0]["expect"].update(outcome="maybe"), "outcome must be"),
        (lambda d: d["cases"][0].update(prompt=" "), "prompt"),
        (lambda d: d["cases"].append(dict(d["cases"][0])), "duplicate"),
        (lambda d: d.update(cases=[]), "non-empty"),
        (lambda d: d["cases"][0].update(extra=1), "unknown keys"),
    ],
)
def test_parse_rejects(mutate, message):
    doc = copy.deepcopy(GOOD)
    mutate(doc)
    with pytest.raises(ValueError, match=message):
        parse(doc)


YAML = "name: demo\ncases:\n  - {id: a1, prompt: hi, expect: {outcome: answer}}\n"


def test_load_dir_requires_name_to_match_file(tmp_path):
    (tmp_path / "other.yaml").write_text(YAML)
    with pytest.raises(ValueError, match="must equal the file name"):
        load_dir(tmp_path)


def test_load_dir_ok(tmp_path):
    (tmp_path / "demo.yaml").write_text(YAML)
    assert list(load_dir(tmp_path)) == ["demo"]
