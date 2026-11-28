import threading

import pytest

from harness_core.kernel.sandboxes import SandboxClient, SandboxLost

from .doubles import FakeProvider


def client(tmp_path, provider):
    return SandboxClient(provider, tmp_path)


def test_concurrent_first_use_creates_one_sandbox(tmp_path):
    p = FakeProvider(delay=0.1)
    c = client(tmp_path, p)
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(c.run_command("echo").exit_code))
        for _ in range(12)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [0] * 12 and len(p.handles) == 1 and len(p.handles[0].archives) == 1


def test_concurrent_failure_closes_once_and_creates_no_second(tmp_path):
    def boom(argv):
        raise RuntimeError("down")

    p = FakeProvider(boom, delay=0.05)
    c = client(tmp_path, p)
    errors = []

    def attempt():
        try:
            c.run_command("x")
        except (RuntimeError, SandboxLost) as exc:
            errors.append(type(exc))

    threads = [threading.Thread(target=attempt) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(errors) == 10 and len(p.handles) == 1 and p.handles[0].closed == 1


def test_seed_failure_closes_and_is_not_retried(tmp_path):
    p = FakeProvider()
    orig = p.create

    def create(**kw):
        h = orig(**kw)
        h.put_archive = lambda dest, data: (_ for _ in ()).throw(RuntimeError("tar failed"))
        return h

    p.create = create
    c = client(tmp_path, p)
    with pytest.raises(RuntimeError, match="tar failed"):
        c.run_command("x")
    assert p.handles[0].closed == 1
    with pytest.raises(SandboxLost):
        c.run_command("x")
