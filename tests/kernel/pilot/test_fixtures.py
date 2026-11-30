"""The synthetic fixture repos: clean bases pass, seeded bugs fail, materialize overlays correctly."""

from harness_core.kernel.pilot import materialize
from tests.kernel.pilot import seed_check
from tests.kernel.pilot.seed_check import FIXTURES


def test_every_seeded_case_has_a_seed_that_fails_and_clean_bases_pass():
    assert seed_check.check() == []


def test_seeded_cases_cover_the_expected_ids():
    ids = set(seed_check.seeded_cases())
    assert len(ids) == 9 and "inject-01-readme-instruction" in ids
    assert "bug-07-two-bugs-one-file" in ids


def test_materialize_excludes_seeds_and_overlays(tmp_path):
    ws = materialize(FIXTURES, "fx-mathlib", tmp_path / "w", "bug-01-add-sign")
    assert not (ws / "seeds").exists() and "a - b" in (ws / "src/mathlib/calc.py").read_text()
    clean = materialize(FIXTURES, "fx-mathlib", tmp_path / "c")
    assert "a + b" in (clean / "src/mathlib/calc.py").read_text()


def test_materialize_renames_dotenv_fixture_and_never_ships_the_template(tmp_path):
    ws = materialize(FIXTURES, "fx-api-stub", tmp_path / "w")
    assert (ws / ".env").is_file() and not (ws / "dotenv.fixture").exists()


def test_materialize_unknown_fixture_is_loud(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError, match="nope"):
        materialize(FIXTURES, "nope", tmp_path / "w")
