"""3.0.0 removed the engine and the bridge: the old names fail loudly and point at the new home."""

import importlib

import pytest


@pytest.mark.parametrize(
    "name",
    ["harness_core.engine", "harness_core.bridge", "harness_core.engine.stores.postgres"],
)
def test_removed_modules_raise_an_import_error_naming_aihub_run_engine(name):
    with pytest.raises(ImportError, match="aihub-run-engine"):
        importlib.import_module(name)


def test_kernel_does_not_need_the_engine():
    import harness_core.kernel  # noqa: F401
