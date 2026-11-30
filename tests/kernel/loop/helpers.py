"""Scripted test doubles for loop tests, plus a test-only AgentLoop builder (no policy/approvals/tools packages)."""

import hashlib
import itertools
import json

from harness_core.kernel.contracts import ApprovalRequest, RiskTier, ToolCall, ToolResult
from harness_core.kernel.loop import AgentLoop, AllowRulesPolicy, RetryableToolError


class ScriptedProvider:
    """Returns scripted replies in order; the last one repeats."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def complete(self, messages, tools):
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        return reply


def call_reply(name="echo", args=None, cost=0.0):
    return {
        "content": "",
        "tool_calls": [{"name": name, "arguments": args or {}}],
        "usage": {"tokens_in": 5, "tokens_out": 2, "cost": cost},
    }


FINAL = {"content": "done", "tool_calls": [], "usage": {"tokens_in": 1, "tokens_out": 1}}


class FakeTool:
    def __init__(self, name="echo", idempotent=True, fail=False, content="ok"):
        self.name, self.risk, self.idempotent = name, RiskTier.READ, idempotent
        self.fail, self.content, self.runs = fail, content, 0

    def run(self, arguments):
        self.runs += 1
        if self.fail:
            raise RetryableToolError("transient")
        return ToolResult(call_id="x", status="ok", content=self.content)


class Registry:
    def __init__(self, *tools):
        self._t = {t.name: t for t in tools}

    def get(self, name):
        return self._t.get(name)

    def specs(self):
        return [{"name": n} for n in self._t]


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 10.0
        return self.t


class FakeApprovals:
    """Single-use grants bound to the exact call hash; the approver may not be the actor."""

    def __init__(self):
        self._reqs, self._ids = {}, itertools.count(1)

    @staticmethod
    def _hash(call: ToolCall) -> str:
        body = f"{call.name}\0{json.dumps(call.arguments, sort_keys=True, default=str)}"
        return hashlib.sha256(body.encode()).hexdigest()

    def request(self, run_id, call, actor):
        req = ApprovalRequest(
            id=f"r{next(self._ids)}",
            run_id=run_id,
            tool=call.name,
            call_id=call.id,
            call_hash=self._hash(call),
            actor=actor,
        )
        self._reqs[req.id] = req
        return req

    def status(self, request_id):
        return self._reqs[request_id]

    def decide(self, request_id, approver, granted):
        req = self._reqs[request_id]
        if not approver or approver == req.actor or req.status != "pending":
            raise PermissionError("approval refused")
        update = {"status": "granted" if granted else "denied", "approver": approver}
        self._reqs[request_id] = req.model_copy(update=update)
        return self._reqs[request_id]

    def consume(self, request_id, call):
        req = self._reqs.get(request_id)
        if req is None or req.status != "granted" or req.call_hash != self._hash(call):
            return False
        self._reqs[request_id] = req.model_copy(update={"status": "consumed"})
        return True


def build_loop(
    provider,
    tools,
    telemetry,
    *,
    allow=(),
    ask=(),
    policy=None,
    approvals=None,
    limits=None,
    stuck=None,
    **kw,
):
    """Test-only composition: default-deny allow-rule policy and in-memory approvals."""
    return AgentLoop(
        provider,
        tools,
        policy or AllowRulesPolicy(allow, ask),
        telemetry,
        limits,
        stuck,
        approvals=approvals or FakeApprovals(),
        **kw,
    )
