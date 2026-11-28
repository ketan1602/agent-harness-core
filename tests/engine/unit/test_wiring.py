"""Configuration from the environment: required values are loud and name only the variable."""

import pytest

from harness_core.engine.wiring import build_engine, env_number, require_env


def test_missing_or_empty_required_variable_names_it(monkeypatch):
    monkeypatch.delenv("HARNESS_ENGINE_X", raising=False)
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_X must be set"):
        require_env("HARNESS_ENGINE_X")
    monkeypatch.setenv("HARNESS_ENGINE_X", "")
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_X"):
        require_env("HARNESS_ENGINE_X")


def test_malformed_number_names_the_variable_not_the_value(monkeypatch):
    monkeypatch.setenv("HARNESS_ENGINE_N", "hunter2-not-a-number")
    with pytest.raises(RuntimeError) as err:
        env_number("HARNESS_ENGINE_N", float)
    assert "HARNESS_ENGINE_N" in str(err.value) and "hunter2" not in str(err.value)


def test_numbers_parse_and_optional_ones_may_be_absent(monkeypatch):
    monkeypatch.setenv("HARNESS_ENGINE_N", "2.5")
    assert env_number("HARNESS_ENGINE_N", float) == 2.5
    monkeypatch.delenv("HARNESS_ENGINE_N")
    assert env_number("HARNESS_ENGINE_N", int, required=False) is None
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_N must be set"):
        env_number("HARNESS_ENGINE_N", int)


def test_build_engine_has_no_default_connection_string(monkeypatch):
    pytest.importorskip("harness_core.engine.stores.postgres")
    monkeypatch.delenv("HARNESS_ENGINE_DATABASE_URL", raising=False)
    monkeypatch.setenv("HARNESS_ENGINE_LEASE_TTL_S", "30")
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_DATABASE_URL"):
        build_engine()
