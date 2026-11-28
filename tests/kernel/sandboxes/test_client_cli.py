import pytest

from harness_core.kernel.sandboxes import DockerProvider, SandboxClient, SandboxLost

from .fake_docker import FakeDocker


def test_through_the_docker_provider_end_to_end_with_a_fake_cli(tmp_path, monkeypatch):
    monkeypatch.setenv("LEAKY_API_TOKEN", "sup3r-secret-value")
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "a.txt").write_text("a")
    fake = FakeDocker(tmp_path)
    fake.set(exec_text="done")
    c = SandboxClient(DockerProvider("img", docker=str(fake.path)), tmp_path / "work")
    assert c.run_command("echo hi there").stdout == "done"
    c.run_command("echo again")
    assert len(fake.of("run")) == 1 and len(fake.uploads()) == 1
    assert fake.execs() == [["echo", "hi", "there"], ["echo", "again"]]
    assert all("LEAKY_API_TOKEN" not in call["env"] for call in fake.calls())
    c.close()
    assert fake.of("rm")[0]["argv"][:2] == ["rm", "-f"]


def test_real_timeout_through_the_cli_closes_the_container(tmp_path):
    fake = FakeDocker(tmp_path)
    fake.set(exec_sleep=5)
    c = SandboxClient(DockerProvider("img", docker=str(fake.path)), tmp_path, timeout=1.5)
    r = c.run_command("sleep 100")
    assert r.exit_code == 124
    assert len(fake.of("rm")) == 1
    with pytest.raises(SandboxLost):
        c.run_command("x")
    assert len(fake.of("run")) == 1


def test_real_output_cap_through_the_cli(tmp_path):
    fake = FakeDocker(tmp_path)
    fake.set(exec_out_bytes=300_000)
    c = SandboxClient(DockerProvider("img", docker=str(fake.path)), tmp_path, max_output_bytes=2000)
    r = c.run_command("flood")
    assert len(r.stdout) == 2000 and "truncated" in r.stderr and r.exit_code == 0
