"""InSandboxWorkspace: the file-tool backend whose single source of truth is the sandbox's own
workspace. Same tool-facing methods as the host `Workspace`, but every read, write, listing and
walk goes through the `ToolSandbox` protocol (run_command, read_file, upload_file), so files a
command writes and files a tool writes are the same files. Paths are confined lexically here
(`check_rel`) and by realpath inside the sandbox."""

from __future__ import annotations

from typing import Any

from harness_core.kernel.protocols import ToolSandbox
from harness_core.kernel.sandboxes.scripts import command, parse
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.workspace import check_rel

_SNAPSHOT_SKIP = frozenset({"__pycache__", ".pytest_cache", ".git"})  # as state.snapshot on host


class InSandboxWorkspace:
    def __init__(
        self,
        sandbox: ToolSandbox,
        max_read_bytes: int = 200_000,
        max_write_bytes: int = 200_000,
        python: str = "python3",
    ) -> None:
        self._sb, self._python = sandbox, python
        self.max_read_bytes, self.max_write_bytes = max_read_bytes, max_write_bytes

    def _probe(self, mode: str, rel: str, skip: frozenset[str] = frozenset()) -> dict[str, Any]:
        res = self._sb.run_command(command(self._python, mode, rel, skip))
        if getattr(res, "exit_code", 1) != 0:
            raise ToolError("workspace probe failed")
        return parse(res.stdout)

    def read_text(self, rel: str) -> str:
        rel = check_rel(rel)
        doc = self._probe("stat", rel)
        if doc["status"] == "none" or doc["kind"] != "file":
            raise ToolError(f"not a file: {rel}")
        if doc["size"] > self.max_read_bytes:
            raise ToolError(f"file too large (over {self.max_read_bytes} bytes)")
        try:
            return self._sb.read_file(rel).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("not a UTF-8 text file") from exc

    def write_text(self, rel: str, text: str) -> None:
        rel = check_rel(rel)
        if len(text.encode()) > self.max_write_bytes:
            raise ToolError(f"content too large (over {self.max_write_bytes} bytes)")
        if self._probe("prepare", rel)["kind"] == "dir":  # refuse to replace a directory
            raise ToolError(f"is a directory: {rel}")
        self._sb.upload_file(rel, text.encode("utf-8"))

    def list_dir(self, rel: str) -> list[str]:
        doc = self._probe("list", check_rel(rel))
        if doc["status"] == "none" or doc["kind"] != "dir":
            raise ToolError(f"not a directory: {rel}")
        return list(doc["entries"])

    def files(self, rel: str, skip: frozenset[str]) -> list[tuple[str, int]]:
        doc = self._probe("files", check_rel(rel), skip)
        if doc["status"] == "none":
            raise ToolError(f"no such path: {rel}")
        return sorted((path, int(size)) for path, size in doc["files"])

    def snapshot(self) -> dict[str, str]:
        doc = self._probe("snapshot", ".", _SNAPSHOT_SKIP)
        return {path: digest for path, digest in doc["files"]}
