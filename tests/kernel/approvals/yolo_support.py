"""Shared rig for the YOLO tests: real build_loop, TierPolicy, approvals and scripted provider."""

from harness_core.kernel.approvals import InMemoryApprovals
from harness_core.kernel.loop import StuckDetector, build_loop, run_yolo
from harness_core.kernel.policy import TierPolicy
from harness_core.kernel.trace import InMemoryTelemetry

from ..hardline.helpers import Registry
from ..loop.helpers import ScriptedProvider


def rig(tool, *replies, policy=None, approvals=None, allow=None):
    tel, ap = InMemoryTelemetry(), approvals or InMemoryApprovals()
    loop = build_loop(
        ScriptedProvider(*replies),
        Registry(tool),
        tel,
        policy=policy or TierPolicy(allow=allow if allow is not None else [tool.name]),
        approvals=ap,
        stuck=StuckDetector(threshold=99),
    )
    return loop, ap, tel


def yolo(loop, ap, tel, **kw):
    return run_yolo(loop, "go", ap, enabled=True, telemetry=tel, tools=loop._tools, **kw)


def bypasses(tel):
    return [e for e in tel.events if e.kind == "approval.yolo_bypass"]
