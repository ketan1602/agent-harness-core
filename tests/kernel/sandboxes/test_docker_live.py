"""LIVE container tests. Skipped unless the docker daemon answers AND HARNESS_SANDBOX_TEST_IMAGE
names an image that is ALREADY present locally (checked with `docker image inspect`; nothing is
ever pulled). The image must provide `tail`, `tar`, `python3` and `cat`; a slim python image does.
Run: HARNESS_SANDBOX_TEST_IMAGE=<image> pytest tests/kernel/sandboxes -m docker -q"""

from __future__ import annotations

import contextlib
import os
import subprocess

import pytest

from harness_core.kernel.sandboxes import (
    DockerProvider,
    SandboxClient,
    SandboxError,
    SandboxLost,
)
from harness_core.kernel.tools import workspace_tools

IMAGE_ENV = "HARNESS_SANDBOX_TEST_IMAGE"


def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *args], check=False, capture_output=True, text=True, timeout=60
    )


def _ready() -> bool:
    image = os.environ.get(IMAGE_ENV, "")
    if not image:
        return False
    try:
        return (
            _docker("info").returncode == 0 and _docker("image", "inspect", image).returncode == 0
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(
        not _ready(), reason=f"needs a docker daemon and a local image in {IMAGE_ENV}"
    ),
]


def _exists(name: str) -> bool:
    return bool(_docker("ps", "-a", "-q", "--filter", f"name=^{name}$").stdout.strip())


@pytest.fixture
def provider():
    p = DockerProvider(os.environ[IMAGE_ENV], memory="128m", pids=32)
    yield p
    p.remove_leaked()  # whatever a failing test left behind


@pytest.fixture
def box(provider, tmp_path):
    (tmp_path / "seed.txt").write_text("seeded")
    c = SandboxClient(provider, tmp_path, timeout=20)
    yield c
    with contextlib.suppress(SandboxError):  # teardown must not mask the test result
        c.close()


def sh(box, *argv: str):
    import shlex

    return box.run_command(shlex.join(argv))


def test_runs_as_non_root(box):
    assert sh(box, "id", "-u").stdout.strip() not in ("", "0")


def test_the_seeded_file_is_there_and_secrets_are_not(provider, tmp_path):
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / ".env").write_text("SECRET=1")
    c = SandboxClient(provider, tmp_path, timeout=20)
    try:
        assert sh(c, "cat", "a.txt").stdout == "a"
        assert sh(c, "ls", "-A").stdout.split() == ["a.txt"]
    finally:
        c.close()


def test_the_network_is_unreachable(box):
    code = "import socket;socket.create_connection(('1.1.1.1', 53), timeout=3)"
    r = box.run_code(code)
    assert r.exit_code != 0 and "Traceback" in r.stderr


def test_writing_outside_the_workspace_fails(box):
    assert sh(box, "touch", "/outside.txt").exit_code != 0
    assert sh(box, "touch", "/usr/outside.txt").exit_code != 0
    reg = workspace_tools(".", box)
    assert reg.get("write_file").run({"path": "../escape.txt", "content": "x"}).failed
    assert reg.get("write_file").run({"path": "/etc/x", "content": "x"}).failed


def test_the_root_filesystem_is_read_only(box):
    r = sh(box, "touch", "/etc/harness-probe")
    assert r.exit_code != 0 and "ead-only" in r.stderr
    assert sh(box, "touch", "/workspace/ok.txt").exit_code == 0


def test_the_memory_limit_bites(box):
    r = box.run_code("b = bytearray(600 * 1024 * 1024); b[::4096] = b'x' * len(b[::4096])")
    assert r.exit_code != 0  # OOM-killed (137) or MemoryError


def test_the_pids_limit_bites(box):
    code = (
        "import subprocess\nkids = []\n"
        "try:\n    [kids.append(subprocess.Popen(['sleep', '30'])) for _ in range(200)]\n"
        "except OSError:\n    print('limited', len(kids))\n"
        "[k.kill() for k in kids]"
    )
    r = box.run_code(code)
    assert "limited" in r.stdout


def test_a_runaway_process_is_killed_by_the_timeout_and_the_box_is_gone(provider, tmp_path):
    c = SandboxClient(provider, tmp_path, timeout=3)
    assert sh(c, "true").exit_code == 0
    name = c._box.name
    r = c.run_code("while True: pass")
    assert r.exit_code == 124
    assert not _exists(name)
    with pytest.raises(SandboxLost):
        sh(c, "true")


def test_files_written_by_file_tools_are_visible_to_the_shell_and_back(box):
    reg = workspace_tools(".", box)
    assert not reg.get("write_file").run({"path": "d/new file.txt", "content": "hello"}).failed
    assert sh(box, "cat", "d/new file.txt").stdout == "hello"
    sh(box, "cp", "d/new file.txt", "copy.txt")
    assert reg.get("read_file").run({"path": "copy.txt"}).content == "hello"
    assert "seed.txt:1:seeded" in reg.get("grep").run({"pattern": "seeded"}).content


def test_a_leaked_container_is_found_and_removed(provider):
    h = provider.create()  # never closed: simulates a crashed caller
    assert _exists(h.name)
    assert provider.remove_leaked() >= 1
    assert not _exists(h.name)


def test_close_removes_the_container(provider):
    h = provider.create()
    h.close()
    assert not _exists(h.name)
