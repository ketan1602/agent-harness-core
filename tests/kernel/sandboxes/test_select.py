import pytest

from harness_core.kernel.sandboxes import (
    DockerProvider,
    SandboxClient,
    SandboxConfigError,
    sandbox_factory_from_env,
    select_sandbox,
)
from harness_core.kernel.tools import UnsafeLocalSandbox


@pytest.mark.parametrize("env", [{}, {"HARNESS_SANDBOX": ""}, {"HARNESS_SANDBOX": "container"}])
def test_unset_or_unknown_is_a_loud_error_naming_the_variable(env):
    with pytest.raises(SandboxConfigError, match="HARNESS_SANDBOX") as exc:
        sandbox_factory_from_env(env)
    assert "container" not in str(exc.value)  # the offending value is not echoed


def test_reads_the_process_environment_by_default(monkeypatch):
    with pytest.raises(SandboxConfigError, match="HARNESS_SANDBOX"):
        sandbox_factory_from_env()
    monkeypatch.setenv("HARNESS_SANDBOX", "local")
    assert sandbox_factory_from_env() is UnsafeLocalSandbox


def test_local_returns_the_existing_local_sandbox(tmp_path):
    sb = select_sandbox(tmp_path, {"HARNESS_SANDBOX": "local"})
    assert isinstance(sb, UnsafeLocalSandbox)


def test_docker_requires_the_image_variable():
    with pytest.raises(SandboxConfigError, match="HARNESS_SANDBOX_IMAGE"):
        sandbox_factory_from_env({"HARNESS_SANDBOX": "docker"})


def test_docker_builds_a_lazy_client_without_touching_docker(tmp_path):
    env = {
        "HARNESS_SANDBOX": "docker",
        "HARNESS_SANDBOX_IMAGE": "img:local",
        "HARNESS_SANDBOX_MEMORY": "128m",
        "HARNESS_SANDBOX_CPUS": "0.5",
        "HARNESS_SANDBOX_PIDS": "32",
        "HARNESS_SANDBOX_TIMEOUT_S": "7",
        "HARNESS_SANDBOX_PYTHON": "python3.12",
    }
    sb = select_sandbox(tmp_path, env)
    assert isinstance(sb, SandboxClient)
    cfg = sb._provider.config
    assert isinstance(sb._provider, DockerProvider)
    assert (cfg.image, cfg.memory, cfg.cpus, cfg.pids) == ("img:local", "128m", 0.5, 32)
    assert (sb._timeout, sb._python) == (7.0, "python3.12")


@pytest.mark.parametrize("var", ["HARNESS_SANDBOX_CPUS", "HARNESS_SANDBOX_PIDS"])
def test_a_malformed_number_names_the_variable_not_the_value(var):
    env = {"HARNESS_SANDBOX": "docker", "HARNESS_SANDBOX_IMAGE": "i", var: "not-a-number"}
    with pytest.raises(SandboxConfigError, match=var) as exc:
        sandbox_factory_from_env(env)
    assert "not-a-number" not in str(exc.value)
