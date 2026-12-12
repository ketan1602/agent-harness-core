"""The coding toolset factory: five file tools plus shell, all acting on one sandbox's workspace."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from harness_core.kernel.protocols import ToolSandbox
from harness_core.kernel.tools.fs_read import Grep, ListDir, ReadFile
from harness_core.kernel.tools.fs_write import EditFile, WriteFile
from harness_core.kernel.tools.registry import ToolRegistry
from harness_core.kernel.tools.shell import ShellTool

_IN_SANDBOX_NEEDS = ("run_command", "read_file", "upload_file")


def _workspace_of(sandbox: ToolSandbox) -> Any:
    """The sandbox's own workspace when it has one; otherwise the in-sandbox workspace, which only
    needs the ToolSandbox protocol. Anything less fails loudly."""
    own = getattr(sandbox, "workspace", None)
    if own is not None:
        return own()
    if not all(callable(getattr(sandbox, name, None)) for name in _IN_SANDBOX_NEEDS):
        raise TypeError(
            "sandbox must expose workspace() or run_command/read_file/upload_file "
            "for the in-sandbox workspace"
        )
    from harness_core.kernel.sandboxes.workspace import InSandboxWorkspace  # avoids an import cycle

    return InSandboxWorkspace(sandbox)


def workspace_tools(
    root: Any, sandbox: ToolSandbox, *, shell_allowed: Sequence[Sequence[str]] = (), **kw: Any
) -> ToolRegistry:
    """The coding toolset on the given sandbox's workspace (one source of truth). `root` is kept for
    callers; the workspace comes from the sandbox itself (`workspace()`), or is built over the
    sandbox's file and command methods when it offers none."""
    ws = _workspace_of(sandbox)
    return ToolRegistry(
        [
            ReadFile(ws, **kw),
            ListDir(ws, **kw),
            Grep(ws, **kw),
            WriteFile(ws, **kw),
            EditFile(ws, **kw),
            ShellTool(sandbox, allowed=shell_allowed, **kw),
        ]
    )
