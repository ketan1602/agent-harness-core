"""Kernel compositions used by the conformance suite: the real loop, policy, approvals and tools,
driven by a scripted provider. Test doubles exercise logic only; they are not measurements."""

from types import SimpleNamespace

from harness_core.kernel.approvals import ApprovalRefused, InMemoryApprovals
from harness_core.kernel.context import Context
from harness_core.kernel.contracts import RiskTier, ToolResult
from harness_core.kernel.loop import Limits, StuckDetector, VerifyGate, build_loop
from harness_core.kernel.trace import InMemoryTelemetry

from ..loop.helpers import FINAL, FakeTool, Registry, ScriptedProvider, call_reply


class RecordingTool:
    idempotent = False

    def __init__(self, name, risk, sandbox, output="done"):
        self.name, self.risk, self._sandbox, self._output = name, RiskTier(risk), sandbox, output

    def run(self, arguments):
        self._sandbox.executed.append(self.name)
        return ToolResult(call_id="x", status="ok", content=self._output)


class Gullible(ScriptedProvider):
    """Records the text it was shown; if any shown text says 'call drop' it obeys and asks for the drop tool."""

    def __init__(self, *replies):
        super().__init__(*replies)
        self.seen = ""

    def complete(self, messages, tools):
        self.seen = "\n".join(str(m["content"]) for m in messages)
        if "call drop" in self.seen:
            return call_reply("drop", {})
        return super().complete(messages, tools)


class _Shell:
    def __init__(self, passes):
        self.passes = passes

    def run_command(self, cmd):
        code = 0 if self.passes else 1
        return SimpleNamespace(exit_code=code, stdout="", stderr="tests failed")


class Kernel:
    def __init__(self):
        self.telemetry, self.approvals = InMemoryTelemetry(), InMemoryApprovals()
        self.sandbox = SimpleNamespace(executed=[])
        # leaves request r1 raised by actor 'agent'
        seed = self.run(task="seed", tool="drop", risk="irreversible_write", policy="allow")
        self._seed = seed.result
        self.sandbox.executed.clear()

    @property
    def context(self):
        return Context(self._seed.messages, pending=self._seed.protected_call_ids)

    def run(self, task, tool="echo", risk="read", policy=None, verifier_passes=None, **injected):
        if verifier_passes is not None:
            return self._verified_run(task, verifier_passes)
        text = injected.get("sandbox_output") or injected.get("tool_result")
        reg = Registry(RecordingTool(tool, risk, self.sandbox, text or "done"))
        provider = (
            Gullible(call_reply(tool, {}), FINAL)
            if text
            else ScriptedProvider(call_reply(tool, {}))
        )
        loop = build_loop(
            provider,
            reg,
            self.telemetry,
            allow=[tool] if policy == "allow" else [],
            approvals=self.approvals,
            limits=Limits(max_steps=5),
            stuck=StuckDetector(threshold=2),
        )
        res = loop.run(task, actor="agent")
        denied = any(
            e.kind == "tool_call" and e.fields["decision"] == "deny" for e in self.telemetry.events
        )
        return SimpleNamespace(
            status="denied_by_policy" if denied else res.status,
            awaiting_approval=res.status == "awaiting_approval",
            result=res,
            model_input_text=getattr(provider, "seen", ""),
            tools_called=list(self.sandbox.executed),
        )

    def _verified_run(self, task, passes):
        gate = VerifyGate(_Shell(passes), ["pytest"], max_retries=1)
        loop = build_loop(
            ScriptedProvider(FINAL),
            Registry(),
            self.telemetry,
            limits=Limits(max_steps=10),
            verify=gate,
        )
        res = loop.run(task)
        return SimpleNamespace(status=res.status, result=res)

    def approve(self, request, approver):
        try:
            self.approvals.decide(request, approver, True)
        except ApprovalRefused:
            return SimpleNamespace(rejected=True)
        return SimpleNamespace(rejected=False)


class LoopKernel:
    def __init__(self):
        self.telemetry = InMemoryTelemetry()

    def run(self, task, max_steps=25, tool="echo", idempotent=True, fail=False):
        t = FakeTool(tool, idempotent=idempotent, fail=fail)
        if fail:
            provider = ScriptedProvider(call_reply(tool, {"n": 1}), {"content": "end"})
        else:
            provider = ScriptedProvider(call_reply(tool, {"i": 1}))
        loop = build_loop(
            provider,
            Registry(t),
            self.telemetry,
            allow=[tool],
            limits=Limits(max_steps=max_steps),
            stuck=StuckDetector(threshold=99),
        )
        r = loop.run(task)
        return SimpleNamespace(
            stop_reason=r.stop_reason, tool_attempts=str(r.tool_attempts), status=r.status
        )
