import pytest

from harness_core.kernel.sandboxes import DockerProvider
from harness_core.kernel.tools import LocalSandbox, UnsafeLocalSandbox


def test_unsafe_local_sandbox_warns(tmp_path):
    with pytest.warns(DeprecationWarning, match="4.0.0.*aihub-sandbox.*fake_sandbox"):
        UnsafeLocalSandbox(tmp_path)


def test_local_sandbox_alias_warns(tmp_path):
    with pytest.warns(DeprecationWarning, match="UnsafeLocalSandbox"):
        LocalSandbox(tmp_path)


def test_docker_provider_warns():
    with pytest.warns(DeprecationWarning, match="4.0.0.*aihub-sandbox.*fake_sandbox"):
        DockerProvider("img:local")
