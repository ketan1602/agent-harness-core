"""In-memory sandbox for tests: the replacement for UnsafeLocalSandbox and DockerProvider.

`FakeSandboxProvider` satisfies `SandboxProvider`; its handles satisfy `SandboxHandle`. Files live
in a dict; `exec` runs nothing and answers from an optional `responder(argv) -> ExecResult` (default:
exit 0, no output) while recording every call in `handle.calls`."""

from __future__ import annotations

import io
import posixpath
import tarfile
from collections.abc import Callable, Sequence

from harness_core.kernel.sandboxes.errors import SandboxFileError, SandboxLost
from harness_core.kernel.sandboxes.protocol import ExecResult

Responder = Callable[[Sequence[str]], ExecResult]


class FakeSandbox:
    def __init__(self, network: bool = False, responder: Responder | None = None) -> None:
        self.network, self.files, self.calls, self.closed = network, {}, [], False
        self._responder = responder or (lambda argv: ExecResult(0))

    def _live(self) -> None:
        if self.closed:
            raise SandboxLost("fake sandbox is closed")

    def exec(
        self, argv: Sequence[str], *, cwd: str | None = None, timeout: float = 30.0,
        max_output_bytes: int = 1_000_000, **_,
    ) -> ExecResult:  # fmt: skip
        self._live()
        self.calls.append((list(argv), cwd))
        return self._responder(argv)

    def put_archive(self, dest: str, data: bytes) -> None:
        self._live()
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for m in tar.getmembers():
                if m.isfile():
                    self.files[posixpath.join(dest, m.name)] = tar.extractfile(m).read()

    def put_file(self, path: str, content: bytes) -> None:
        self._live()
        if not posixpath.isabs(path):
            raise SandboxFileError(f"path must be absolute: {path}")
        self.files[posixpath.normpath(path)] = bytes(content)

    def get_file(self, path: str, max_bytes: int) -> bytes:
        self._live()
        data = self.files.get(posixpath.normpath(path))
        if data is None:
            raise SandboxFileError(f"no such file: {path}")
        if len(data) > max_bytes:
            raise SandboxFileError(f"file too large: {path}")
        return data

    def close(self) -> None:
        self.closed = True


class FakeSandboxProvider:
    def __init__(self, responder: Responder | None = None) -> None:
        self._responder, self.created = responder, []

    def create(self, *, network: bool = False) -> FakeSandbox:
        handle = FakeSandbox(network, self._responder)
        self.created.append(handle)
        return handle
