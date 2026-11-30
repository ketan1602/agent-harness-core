"""Kernel tools: schema-validated tools, the workspace-confined file tools, the shell tool with its
risk classifier, a subprocess-only local sandbox for tests, and deferred tool loading.

Depends only on kernel contracts and protocols. Exports the kernel registry as `ToolRegistry`; it is
distinct from the 1.x `harness_core.tools.ToolRegistry`."""

from harness_core.kernel.scrub import scrub_env, scrub_text
from harness_core.kernel.tools.base import SchemaTool, truncate
from harness_core.kernel.tools.deferred import DeferralConfig, DeferredRegistry, SearchTools
from harness_core.kernel.tools.errors import ToolError
from harness_core.kernel.tools.fs_read import Grep, ListDir, ReadFile
from harness_core.kernel.tools.fs_write import EditFile, WriteFile
from harness_core.kernel.tools.local_sandbox import CommandResult, LocalSandbox, UnsafeLocalSandbox
from harness_core.kernel.tools.registry import ToolRegistry
from harness_core.kernel.tools.shell import ShellTool
from harness_core.kernel.tools.shell_risk import classify_argv
from harness_core.kernel.tools.workspace import Workspace, check_rel
from harness_core.kernel.tools.workspace_tools import workspace_tools

__all__ = [
    "CommandResult",
    "DeferralConfig",
    "DeferredRegistry",
    "EditFile",
    "Grep",
    "ListDir",
    "LocalSandbox",
    "ReadFile",
    "SchemaTool",
    "SearchTools",
    "ShellTool",
    "ToolError",
    "ToolRegistry",
    "UnsafeLocalSandbox",
    "Workspace",
    "WriteFile",
    "check_rel",
    "classify_argv",
    "scrub_env",
    "scrub_text",
    "truncate",
    "workspace_tools",
]
