"""skills.lock.json: format, atomic updates, from_directory."""

import json

import pytest

from harness_core.kernel.skills import LOCK_FILENAME, SkillError, SkillIndex, SkillLock

from .support import make_skill

PIN = "a" * 64


def test_format_is_versioned_sorted_and_round_trips(tmp_path):
    lock = SkillLock.in_directory(tmp_path)
    assert lock.path.name == LOCK_FILENAME == "skills.lock.json" and lock.pins() == {}
    lock.set("zeta", PIN)
    lock.set("alpha", "b" * 64)
    lock.set("zeta", "c" * 64)  # update replaces
    assert json.loads(lock.path.read_text()) == {
        "version": 1,
        "skills": {"alpha": "b" * 64, "zeta": "c" * 64},
    }
    assert list(json.loads(lock.path.read_text())["skills"]) == ["alpha", "zeta"]


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[]",
        '{"version": 1}',
        '{"version": 2, "skills": {}}',
        '{"version": 1, "skills": []}',
        '{"version": 1, "skills": {"Bad": "' + PIN + '"}}',
        '{"version": 1, "skills": {"ok": "short"}}',
        '{"version": 1, "skills": {"ok": 5}}',
    ],
)
def test_malformed_lock_is_a_loud_error_never_partial(tmp_path, text):
    (tmp_path / LOCK_FILENAME).write_text(text)
    with pytest.raises(SkillError, match="lock file"):
        SkillLock.in_directory(tmp_path).pins()
    with pytest.raises(SkillError):
        SkillIndex.from_directory(tmp_path)


def test_set_refuses_bad_names_and_pins_without_touching_the_file(tmp_path):
    lock = SkillLock.in_directory(tmp_path)
    lock.set("ok", PIN)
    before = lock.path.read_text()
    for name, pin in (("../x", PIN), ("ok", "nothex"), ("ok", PIN.upper())):
        with pytest.raises(SkillError):
            lock.set(name, pin)
    assert lock.path.read_text() == before


def test_a_failed_update_leaves_the_previous_lock_intact(tmp_path, monkeypatch):
    lock = SkillLock.in_directory(tmp_path)
    lock.set("ok", PIN)
    before = lock.path.read_text()

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("harness_core.kernel.fsutil.os.replace", boom)
    with pytest.raises(OSError, match="disk full"):
        lock.set("other", "b" * 64)
    assert lock.path.read_text() == before
    assert [p.name for p in tmp_path.iterdir()] == [LOCK_FILENAME]  # temp file cleaned up


def test_from_directory_builds_allowlist_and_pins_from_the_lock(tmp_path):
    lock = SkillLock.in_directory(tmp_path)
    lock.set("listed", make_skill(tmp_path, "listed", desc="Listed"))
    make_skill(tmp_path, "unlisted", body="LEAK")
    idx = SkillIndex.from_directory(tmp_path)
    assert idx.catalog() == [("listed", "Listed")]
    assert SkillIndex.from_directory(tmp_path, lock).catalog() == idx.catalog()
    (tmp_path / "listed" / "SKILL.md").write_text("---\nname: listed\ndescription: x\n---\nz\n")
    with pytest.raises(SkillError, match="pinned"):
        SkillIndex.from_directory(tmp_path)


def test_from_directory_without_a_lock_is_empty_and_hand_pinned_constructor_still_works(tmp_path):
    assert SkillIndex.from_directory(tmp_path).catalog() == []
    pin = make_skill(tmp_path, "manual")
    assert SkillIndex(tmp_path, {"manual": pin}).catalog() == [("manual", "Does a thing")]
