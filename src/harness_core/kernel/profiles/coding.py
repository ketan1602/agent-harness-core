"""Coding profile: workspace tools, TierPolicy, Limits and verify gate via build_loop."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from harness_core.kernel.loop import AgentLoop, Limits, VerifyGate, build_loop
from harness_core.kernel.policy import Rule, TierPolicy
from harness_core.kernel.protocols import Provider, Telemetry, ToolSandbox
from harness_core.kernel.tools import workspace_tools

READ_TOOLS = ("read_file", "list_dir", "grep")
EDIT_TOOLS = ("write_file", "edit_file")
SHELL_ALLOWED = (
    ("python", "-m", "pytest"),
    ("python", "-m", "ruff"),
    ("ruff",),
    ("git", "status"),
    ("git", "diff"),
)
SHELL_ASK = (
    ("rm",),
    ("git", "push"),
    ("git", "reset"),
    ("git", "checkout"),
    ("pip",),
    ("curl",),
    ("wget",),
)  # irreversible or outbound: a human decides
DENY_PATHS = (".env", ".env.*", ".git", ".git/**")
DEFAULT_LIMITS = Limits(max_steps=20, max_cost=0.50, max_wall_seconds=600.0)


def coding_policy(root: str | Path) -> TierPolicy:
    allow = [*READ_TOOLS, *EDIT_TOOLS, *(Rule("shell", p) for p in SHELL_ALLOWED)]
    return TierPolicy(
        allow, ask=[Rule("shell", p) for p in SHELL_ASK], deny_paths=DENY_PATHS, root=root
    )


def coding_loop(
    provider: Provider,
    root: str | Path,
    sandbox: ToolSandbox,
    telemetry: Telemetry,
    verify_argv: Sequence[str],
    *,
    limits: Limits | None = None,
    verify_retries: int = 2,
    **kw,
) -> AgentLoop:
    """Verified outcomes only: the run completes when verify_argv exits 0 in the sandbox, else it
    stops 'verify_failed' or at a limit."""
    return build_loop(
        provider,
        workspace_tools(root, sandbox, shell_allowed=SHELL_ALLOWED),
        telemetry,
        policy=coding_policy(root),
        limits=limits or DEFAULT_LIMITS,
        verify=VerifyGate(sandbox, verify_argv, verify_retries),
        **kw,
    )
