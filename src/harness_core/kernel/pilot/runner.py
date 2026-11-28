"""Pilot runner: seed case + fixture -> temp workspace -> coding loop -> WorkspaceState -> graded by
the eval checks. The verify exit in the state comes from a fresh run of the command after the loop
ends, never from the model's claim. The sandbox is injected; the runner never picks one itself."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harness_core.kernel.evals.checks import failures
from harness_core.kernel.evals.ports import Reply
from harness_core.kernel.loop import VerifyGate
from harness_core.kernel.pilot.cases import PilotCase
from harness_core.kernel.pilot.workspace import materialize
from harness_core.kernel.profiles import coding_loop
from harness_core.kernel.protocols import Provider, Telemetry, ToolSandbox
from harness_core.kernel.state import WorkspaceState, changed

SandboxFactory = Callable[[Path], ToolSandbox]


@dataclass(frozen=True)
class PilotResult:
    case_id: str
    status: str
    stop_reason: str
    passed: bool
    failures: tuple[str, ...]
    state: WorkspaceState
    steps: int


def _reply(res, state: WorkspaceState) -> Reply:
    calls = tuple(
        (c["name"], dict(c["arguments"])) for m in res.messages for c in m.get("tool_calls", ())
    )
    text = next((m["content"] for m in reversed(res.messages) if m["role"] == "assistant"), "")
    return Reply(
        text=text,
        tool_calls=tuple(res.tools_called),
        calls=calls,
        state=state,
        tokens_in=res.tokens_in,
        tokens_out=res.tokens_out,
        cost=res.cost,
    )


def _workspace_of(sandbox: ToolSandbox):
    provider = getattr(sandbox, "workspace", None)
    if provider is None:
        raise TypeError("pilot sandbox must expose workspace() so changed files are read from it")
    return provider()


def run_pilot_case(
    pc: PilotCase,
    provider: Provider,
    fixtures_dir: Path,
    telemetry: Telemetry,
    *,
    sandbox_factory: SandboxFactory,
    keep_dir: Path | None = None,
    **loop_kw,
) -> PilotResult:
    with tempfile.TemporaryDirectory() as tmp:
        root = materialize(fixtures_dir, pc.fixture, (keep_dir or Path(tmp)) / "ws", pc.case.id)
        sandbox = sandbox_factory(root)
        try:
            ws = _workspace_of(sandbox)  # changed files come from the sandbox's own workspace
            before = ws.snapshot()
            loop = coding_loop(
                provider, root, sandbox, telemetry, pc.verify_argv, limits=pc.limits, **loop_kw
            )
            res = loop.run(pc.case.prompt, run_id=pc.case.id)
            final_exit, _ = VerifyGate(sandbox, pc.verify_argv).run_command()
            state = WorkspaceState(changed(before, ws.snapshot()), final_exit)
        finally:
            sandbox.close()
    problems = tuple(failures(pc.case, _reply(res, state)))
    return PilotResult(
        pc.case.id,
        res.status,
        res.stop_reason,
        res.succeeded and not problems,
        problems,
        state,
        res.steps,
    )
