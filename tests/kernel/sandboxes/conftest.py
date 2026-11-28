import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "docker: needs a docker daemon and HARNESS_SANDBOX_TEST_IMAGE naming a local image",
    )


@pytest.fixture(autouse=True)
def _clean_sandbox_env(monkeypatch):
    for name in (
        "HARNESS_SANDBOX",
        "HARNESS_SANDBOX_IMAGE",
        "HARNESS_SANDBOX_MEMORY",
        "HARNESS_SANDBOX_CPUS",
        "HARNESS_SANDBOX_PIDS",
        "HARNESS_SANDBOX_TIMEOUT_S",
        "HARNESS_SANDBOX_PYTHON",
    ):
        monkeypatch.delenv(name, raising=False)
