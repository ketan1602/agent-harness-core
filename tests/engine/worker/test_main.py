"""The worker entry point `python -m harness_core.engine.worker` and its configuration."""

import os
import subprocess
import sys

import pytest

from harness_core.engine.worker import ActivityRegistry
from harness_core.engine.worker.__main__ import load_registry

REGISTRY = ActivityRegistry()


def test_load_registry_resolves_a_module_attribute():
    assert load_registry(f"{__name__}:REGISTRY") is REGISTRY


@pytest.mark.parametrize(
    "spec", ["", "no_colon", "mod:", ":attr", "no.such.module:x", f"{__name__}:nope"]
)
def test_load_registry_failures_name_the_variable(spec):
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_ACTIVITIES"):
        load_registry(spec)


def test_load_registry_rejects_a_non_registry():
    with pytest.raises(TypeError, match="must name an ActivityRegistry"):
        load_registry("os:path")


def _run_module(extra_env):
    env = {k: v for k, v in os.environ.items() if not k.startswith("HARNESS_ENGINE_")}
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-m", "harness_core.engine.worker"],
        check=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_entry_point_fails_loudly_without_configuration():
    done = _run_module({})
    assert done.returncode != 0
    assert "HARNESS_ENGINE_ACTIVITIES must be set" in done.stderr


def test_entry_point_rejects_a_malformed_lease_ttl_before_connecting():
    done = _run_module(
        {"HARNESS_ENGINE_ACTIVITIES": f"{__name__}:REGISTRY", "HARNESS_ENGINE_LEASE_TTL_S": "soon"}
    )
    assert done.returncode != 0 and "HARNESS_ENGINE_LEASE_TTL_S" in done.stderr
