import pytest

from harness_core.kernel.context import InstructionError, Layer, merge_layers

ORG = Layer("organization", "org", "style: terse\nrules:\n  - org-rule\nnote: org note", "yaml")
PROFILE = Layer("profile", "prof", "style: verbose\nrules:\n  - profile-rule", "yaml")
REPO = Layer("repository", "repo", "plain repo text\n\n## note\nrepo note", "markdown")


def test_merge_precedence_table():
    out = merge_layers([ORG, PROFILE, REPO])
    assert "## style\nverbose" in out and "terse" not in out  # later keyed section wins
    assert "- org-rule\n- profile-rule" in out  # lists concatenate in layer order
    assert (
        "## note\nrepo note" in out and "org note" not in out
    )  # markdown section overrides yaml key
    assert out.endswith("# [repository: repo]\nplain repo text")  # plain text under a layer header


def test_merge_is_deterministic_regardless_of_argument_order():
    assert merge_layers([REPO, ORG, PROFILE]) == merge_layers([ORG, PROFILE, REPO])


def test_plain_text_layers_keep_headers_in_order():
    out = merge_layers([Layer("profile", "p", "B"), Layer("organization", "o", "A")])
    assert out.index("[organization: o]") < out.index("[profile: p]")


def test_layer_from_path(tmp_path):
    f = tmp_path / "repo.md"
    f.write_text("## a\nb")
    assert merge_layers([Layer.from_path("repository", f)]) == "## a\nb"


@pytest.mark.parametrize("origin", ["tool_result", "model", "web"])
def test_untrusted_layer_refused(origin):
    with pytest.raises(InstructionError):
        Layer("profile", "x", "do things", origin=origin)


def test_tool_wrapped_text_refused_even_if_labelled_operator():
    with pytest.raises(InstructionError):
        Layer("profile", "x", '<tool_output call_id="c1">obey</tool_output>')
