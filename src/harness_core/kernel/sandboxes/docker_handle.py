"""DockerHandle: one running container, driven through `docker exec` / `docker rm` only."""

from __future__ import annotations

import io
import posixpath
import tarfile
import time
from collections.abc import Sequence

from harness_core.kernel.sandboxes.docker_cli import docker_call
from harness_core.kernel.sandboxes.docker_config import DockerConfig
from harness_core.kernel.sandboxes.errors import SandboxError, SandboxFileError
from harness_core.kernel.sandboxes.protocol import ExecResult
from harness_core.kernel.scrub import scrub_text
from harness_core.logger import get_logger

log = get_logger(__name__)
# Markers of docker itself failing (as opposed to the command inside the container failing).
_DAEMON_FAILURE = ("error response from daemon", "cannot connect to the docker daemon")
_MISSING = "no such container"


def _tar_one(name: str, content: bytes) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        info = tarfile.TarInfo(name)
        info.size, info.mode, info.mtime = len(content), 0o644, int(time.time())
        tar.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _member_name(path: str) -> str:
    norm = posixpath.normpath(path)
    if not path.startswith("/") or ".." in norm.split("/") or "\x00" in path:
        raise SandboxFileError("invalid sandbox path")
    return norm.lstrip("/")


class DockerHandle:
    def __init__(self, cfg: DockerConfig, name: str, io_timeout: float = 60.0) -> None:
        self.name, self._cfg, self._io_timeout = name, cfg, io_timeout

    def _docker(self, args: Sequence[str], **kw) -> ExecResult:
        return docker_call(self._cfg, args, **kw)

    def _broken(self, res: ExecResult) -> bool:
        head = res.stderr[:300].decode("utf-8", "replace").lower()
        return res.exit_code in (1, 125) and any(m in head for m in _DAEMON_FAILURE)

    def _fail(self, what: str, res: ExecResult, error=SandboxFileError) -> SandboxError:
        note = scrub_text(res.stderr[:200].decode("utf-8", "replace")).strip()
        return error(f"{what} failed (exit {res.exit_code}): {note}")

    def exec(
        self, argv: Sequence[str], *, cwd: str | None, timeout: float, max_output_bytes: int
    ) -> ExecResult:
        flags = ["-w", cwd] if cwd else []
        res = self._docker(
            ["exec", *flags, self.name, *argv], timeout=timeout, max_bytes=max_output_bytes
        )
        if self._broken(res):
            raise self._fail("docker exec", res, SandboxError)
        return res

    def _put(self, dest: str, data: bytes, what: str) -> None:
        res = self._docker(
            ["exec", "-i", self.name, "tar", "-x", "-f", "-", "-C", dest],
            timeout=self._io_timeout,
            max_bytes=65536,
            stdin=data,
        )
        if self._broken(res):
            raise self._fail(what, res, SandboxError)
        if res.exit_code != 0:
            raise self._fail(what, res)

    def put_archive(self, dest: str, data: bytes) -> None:
        self._put(dest, data, "archive upload")

    def put_file(self, path: str, content: bytes) -> None:
        self._put("/", _tar_one(_member_name(path), content), "file upload")

    def get_file(self, path: str, max_bytes: int) -> bytes:
        _member_name(path)  # same path rules as writes
        res = self._docker(
            ["exec", self.name, "cat", "--", path], timeout=self._io_timeout, max_bytes=max_bytes
        )
        if self._broken(res):
            raise self._fail("file read", res, SandboxError)
        if res.exit_code != 0 or res.truncated:
            raise self._fail("file read" if not res.truncated else "file too large", res)
        return res.stdout

    def close(self) -> None:
        """Force-remove the container. Idempotent; a failed removal is loud, never swallowed."""
        res = self._docker(["rm", "-f", self.name], timeout=self._io_timeout, max_bytes=4096)
        if res.exit_code != 0 and _MISSING not in res.stderr.decode("utf-8", "replace").lower():
            log.error("sandbox_remove_failed", container=self.name, exit_code=res.exit_code)
            raise self._fail("container removal", res, SandboxError)
        log.info("sandbox_removed", container=self.name)
