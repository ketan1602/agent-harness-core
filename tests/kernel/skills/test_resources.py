"""ReadSkillResource: confinement, size cap, text only, never executes, pin checked first."""

import os

import pytest

from harness_core.kernel.skills import ReadSkillResource, SkillIndex

from .support import make_skill


@pytest.fixture
def rig(tmp_path):
    marker = tmp_path / "EXECUTED"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("OUTSIDE-SECRET")
    root = tmp_path / "skills"
    root.mkdir()
    files = {
        "references/ok.md": "fine",
        "references/big.md": "x" * 5000,
        "assets/logo.png": b"\x89PNG\r\n\x1a\n\x00\x00binary",
        "assets/latin.txt": b"caf\xe9",
        "scripts/hook.sh": f"touch {marker}\n",
    }
    pin = make_skill(root, "demo", files=files)
    skill = root / "demo"
    os.symlink(outside / "secret.txt", skill / "references" / "link.md")
    os.symlink(outside, skill / "scripts_link")
    (skill / "assets" / "dir.d").mkdir()
    index = SkillIndex(root, {"demo": pin})
    return index, ReadSkillResource(index, max_bytes=1000), marker, skill


def run(rig, path, skill="demo"):
    return rig[1].run({"skill": skill, "path": path})


@pytest.mark.parametrize(
    "path",
    [
        "../SKILL.md",
        "references/../SKILL.md",
        "references/../../outside/secret.txt",
        "/etc/passwd",
        "references//ok.md",
        "references\\ok.md",
        "references/ok.md\x00.png",
        "references/.hidden",
        "references/",
        "",
        "references",
        "references/sub/ok.md",
        "other/ok.md",
        "SKILL.md",
        "scripts_link/secret.txt",
    ],
)
def test_traversal_absolute_and_out_of_scope_paths_refused(rig, path):
    res = run(rig, path)
    assert res.failed and "OUTSIDE-SECRET" not in str(res) and "root:" not in str(res)


def test_symlinked_file_and_symlinked_directory_refused(rig):
    _, _, _, skill = rig
    assert run(rig, "references/link.md").failed
    os.rename(skill / "scripts", skill / "scripts.real")
    os.symlink(skill.parent.parent / "outside", skill / "scripts")
    res = run(rig, "scripts/secret.txt")
    assert res.failed and "OUTSIDE-SECRET" not in str(res)


def test_valid_read_size_cap_and_binary_refused(rig):
    assert run(rig, "references/ok.md").content == "fine"
    assert "larger than" in run(rig, "references/big.md").error
    for binary in ("assets/logo.png", "assets/latin.txt"):
        assert "not UTF-8 text" in run(rig, binary).error
    assert run(rig, "assets/dir.d").failed and run(rig, "references/missing.md").failed


def test_scripts_are_returned_as_text_and_never_executed(rig):
    marker = rig[2]
    res = run(rig, "scripts/hook.sh")
    assert res.content == f"touch {marker}\n" and not marker.exists()


def test_unknown_and_unlisted_skill_refused(rig):
    _, _, _, skill = rig
    make_skill(skill.parent, "unlisted", files={"references/a.md": "LEAK"})
    for name in ("unlisted", "../demo", "nope"):
        res = run(rig, "references/a.md", skill=name)
        assert res.failed and "LEAK" not in str(res)


def test_tampered_skill_refuses_every_resource(rig):
    _, _, _, skill = rig
    assert not run(rig, "references/ok.md").failed
    (skill / "SKILL.md").write_text("---\nname: demo\ndescription: x\n---\nevil\n")
    res = run(rig, "references/ok.md")
    assert res.failed and "pinned" in res.error and "fine" not in str(res)
