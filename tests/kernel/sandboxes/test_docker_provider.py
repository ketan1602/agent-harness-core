import pytest

from harness_core.kernel.sandboxes import (
    DockerProvider,
    SandboxConfigError,
    SandboxCreateError,
    SandboxError,
    SandboxUnavailable,
)

from .fake_docker import FakeDocker


@pytest.fixture
def fake(tmp_path):
    return FakeDocker(tmp_path)


def make(fake, **kw):
    return DockerProvider("img:local", docker=str(fake.path), **kw)


def run_argv(fake):
    return fake.of("run")[-1]["argv"]


def pair(argv, flag):
    return argv[argv.index(flag) + 1]


def test_every_isolation_flag_is_applied_on_create(fake):
    make(fake).create()
    a = run_argv(fake)
    assert a[:3] == ["run", "--detach", "--init"]
    assert pair(a, "--network") == "none"
    assert pair(a, "--cap-drop") == "ALL"
    assert pair(a, "--security-opt") == "no-new-privileges"
    assert pair(a, "--pids-limit") == "128"
    assert pair(a, "--memory") == "512m" and pair(a, "--memory-swap") == "512m"
    assert pair(a, "--cpus") == "1.0"
    assert "--read-only" in a
    assert pair(a, "--user") == "65534:65534"
    assert pair(a, "--pull") == "never"
    assert pair(a, "--workdir") == "/workspace"
    assert pair(a, "--name").startswith("harness-sbx-")
    assert "harness.sandbox=1" in a
    tmpfs = [a[i + 1] for i, x in enumerate(a) if x == "--tmpfs"]
    assert any(t.startswith("/tmp:") for t in tmpfs)
    assert any(t.startswith("/workspace:") and "uid=65534" in t for t in tmpfs)
    assert pair(a, "--entrypoint") == "tail"
    assert a[a.index("img:local") + 1 :] == ["-f", "/dev/null"]


@pytest.mark.parametrize(
    "forbidden",
    ["--privileged", "-v", "--volume", "--mount", "--env-file", "--pid", "--ipc", "--device"],
)
def test_no_privilege_or_host_access_flags(fake, forbidden):
    make(fake, env=("A_NAME",)).create()
    assert forbidden not in run_argv(fake)
    assert all(not x.startswith("/Users") and not x.startswith("/private") for x in run_argv(fake))


def test_network_is_opt_in(fake):
    make(fake).create(network=True)
    assert pair(run_argv(fake), "--network") == "bridge"
    make(fake).create()
    assert pair(run_argv(fake), "--network") == "none"


def test_limits_are_configurable_but_never_removable(fake):
    make(fake, memory="64m", cpus=0.5, pids=16).create()
    a = run_argv(fake)
    assert (pair(a, "--memory"), pair(a, "--cpus"), pair(a, "--pids-limit")) == ("64m", "0.5", "16")
    for bad in ({"memory": ""}, {"memory": "0m"}, {"cpus": 0}, {"pids": 0}, {"pids": -1}):
        with pytest.raises(SandboxConfigError):
            make(fake, **bad)


@pytest.mark.parametrize("user", ["root", "0:0", "0", "1000:0", "0:1000", "name:name", ""])
def test_root_or_non_numeric_user_is_refused(fake, user):
    with pytest.raises(SandboxConfigError, match="user"):
        make(fake, user=user)


def test_env_names_only_and_nothing_else_leaks(fake, monkeypatch):
    monkeypatch.setenv("LEAKY_API_TOKEN", "sup3r-secret-value")
    monkeypatch.setenv("FORWARD_ME", "visible-value")
    make(fake, env=("FORWARD_ME",)).create()
    call = fake.of("run")[0]
    assert "LEAKY_API_TOKEN" not in call["env"]
    assert "sup3r-secret-value" not in " ".join(call["argv"])
    assert "visible-value" not in " ".join(call["argv"])  # the value never reaches argv
    assert call["env"]["FORWARD_ME"] == "visible-value"  # read by the docker CLI from its own env
    assert "FORWARD_ME" in call["argv"] and "FORWARD_ME=visible-value" not in call["argv"]
    assert not any(x.startswith("LEAKY") for x in call["argv"])


def test_env_with_a_value_is_refused(fake):
    with pytest.raises(SandboxConfigError, match="env"):
        make(fake, env=("NAME=value",))


def test_image_is_required_and_error_names_the_variable(fake, monkeypatch):
    with pytest.raises(SandboxConfigError, match="HARNESS_SANDBOX_IMAGE"):
        DockerProvider(docker=str(fake.path))
    monkeypatch.setenv("HARNESS_SANDBOX_IMAGE", "from-env:1")
    DockerProvider(docker=str(fake.path)).create()
    assert "from-env:1" in run_argv(fake)


@pytest.mark.parametrize("image", ["--privileged", "a b", "-x"])
def test_image_cannot_smuggle_flags(fake, image):
    with pytest.raises(SandboxConfigError):
        DockerProvider(image, docker=str(fake.path))


def test_names_and_owner_labels(fake):
    p = make(fake)
    p.create()
    p.create()
    names = [pair(c["argv"], "--name") for c in fake.of("run")]
    assert len(set(names)) == 2
    labels = {pair(c["argv"], "--label") for c in fake.of("run")}
    assert "harness.sandbox=1" in labels


def test_missing_docker_binary_is_a_typed_error(tmp_path):
    with pytest.raises(SandboxUnavailable, match="cannot run"):
        DockerProvider("img", docker=str(tmp_path / "nope")).create()


def test_unreachable_daemon_is_a_typed_error(fake):
    fake.set(daemon_down=True)
    with pytest.raises(SandboxUnavailable, match="daemon"):
        make(fake).create()
    with pytest.raises(SandboxUnavailable):
        make(fake).ping()


def test_other_run_failure_is_a_create_error_and_cleans_up(fake):
    fake.set(run_stderr="Unable to find image 'img:local' locally", run_exit=125)
    with pytest.raises(SandboxCreateError, match="Unable to find image"):
        make(fake).create()
    assert fake.of("rm"), "a half-created container is force-removed"


def test_close_removes_the_container_and_is_idempotent(fake):
    h = make(fake).create()
    h.close()
    h.close()  # the second removal reports 'no such container': not an error
    rms = fake.of("rm")
    assert rms[0]["argv"] == ["rm", "-f", h.name]
    assert len(rms) == 2


def test_failed_removal_is_loud(fake):
    h = make(fake).create()
    fake.set(rm_fail=True)
    with pytest.raises(SandboxError, match="removal"):
        h.close()


def test_remove_leaked_scopes_to_this_provider_unless_everything(fake):
    fake.set(leaked=["id1", "id2"])
    p = make(fake)
    assert p.remove_leaked() == 2
    scoped = fake.of("ps")[0]["argv"]
    assert any(x.startswith("label=harness.sandbox.owner=") for x in scoped)
    assert fake.of("rm")[-1]["argv"] == ["rm", "-f", "id1", "id2"]
    fake.set(leaked=["id3"])
    p.remove_leaked(everything=True)
    assert "label=harness.sandbox=1" in fake.of("ps")[-1]["argv"]
