import io
import tarfile

import pytest

from harness_core.kernel.sandboxes import SandboxFileError, SandboxLost
from harness_core.kernel.sandboxes.protocol import ExecResult, SandboxHandle, SandboxProvider
from harness_core.testing.fake_sandbox import FakeSandboxProvider


def test_satisfies_ports():
    p = FakeSandboxProvider()
    assert isinstance(p, SandboxProvider)
    assert isinstance(p.create(), SandboxHandle)


def test_network_default_off_and_opt_in():
    p = FakeSandboxProvider()
    assert p.create().network is False
    assert p.create(network=True).network is True


def test_file_roundtrip_and_errors():
    h = FakeSandboxProvider().create()
    h.put_file("/w/a.txt", b"hi")
    assert h.get_file("/w/a.txt", 10) == b"hi"
    with pytest.raises(SandboxFileError):
        h.get_file("/w/a.txt", 1)
    with pytest.raises(SandboxFileError):
        h.get_file("/w/missing", 10)
    with pytest.raises(SandboxFileError):
        h.put_file("rel", b"x")


def test_put_archive_extracts_below_dest():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        info = tarfile.TarInfo("d/x.txt")
        info.size = 3
        tar.addfile(info, io.BytesIO(b"abc"))
    h = FakeSandboxProvider().create()
    h.put_archive("/work", buf.getvalue())
    assert h.get_file("/work/d/x.txt", 10) == b"abc"


def test_exec_records_and_uses_responder():
    p = FakeSandboxProvider(lambda argv: ExecResult(3, stdout=b"o"))
    h = p.create()
    r = h.exec(["ls"], cwd="/w", timeout=1, max_output_bytes=10)
    assert (r.exit_code, r.stdout) == (3, b"o")
    assert h.calls == [(["ls"], "/w")]
    assert p.created == [h]


def test_closed_handle_is_lost_and_close_idempotent():
    h = FakeSandboxProvider().create()
    h.close()
    h.close()
    with pytest.raises(SandboxLost):
        h.exec(["ls"], cwd=None, timeout=1, max_output_bytes=1)
