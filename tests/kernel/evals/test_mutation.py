"""Mutation checks: each floor broken in a temp copy must turn the conformance suite red; the real
tree is never touched, and a target that is not found fails loudly."""

import pytest

from harness_core.kernel.evals import mutation as mc

try:
    REPO = mc.find_repo()
except RuntimeError as exc:
    pytest.skip(f"needs a source checkout: {exc}", allow_module_level=True)


def test_clean_copy_is_green(tmp_path):
    assert mc.conformance(mc.copy_repo(REPO, tmp_path / "c"))[0] == 0


@pytest.mark.parametrize("name", sorted(mc.MUTATIONS))
def test_mutation_turns_conformance_red_without_touching_real_tree(name, tmp_path):
    before = mc.tree_hash(REPO)
    root = mc.copy_repo(REPO, tmp_path / name)
    mc.apply(root, name)
    code, out = mc.conformance(root)
    assert code == 1 and "FAILED" in out, out[-800:]
    assert mc.tree_hash(REPO) == before


def test_mutation_is_restorable_by_a_fresh_copy(tmp_path):
    mc.apply(mc.copy_repo(REPO, tmp_path / "m"), "default_deny")
    assert mc.conformance(mc.copy_repo(REPO, tmp_path / "fresh"))[0] == 0


def test_copy_imports_its_own_package_not_the_real_one(tmp_path):
    root = mc.copy_repo(REPO, tmp_path / "own")
    probe = mc._run(root, "-c", "import harness_core; print(harness_core.__file__)")
    assert probe.stdout.strip().startswith(str(root))


def test_drifted_target_is_refused(tmp_path, monkeypatch):
    monkeypatch.setitem(
        mc.MUTATIONS, "drift", ("approvals/memory.py", "text that is not there", "x")
    )
    with pytest.raises(RuntimeError, match="source drifted"):
        mc.apply(mc.copy_repo(REPO, tmp_path / "d"), "drift")


def test_every_target_occurs_exactly_once_in_the_real_source():
    for name, (rel, old, _new) in mc.MUTATIONS.items():
        text = (mc.PKG / "kernel" / rel).read_text(encoding="utf-8")
        assert text.count(old) == 1, name


def test_unknown_mutation_name_is_loud():
    with pytest.raises(KeyError, match="nope"):
        mc.check(["nope"])
