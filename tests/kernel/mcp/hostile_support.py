"""Shared helpers for the hostile-server tests."""

from harness_core.kernel.mcp import McpClient, McpToolSet

ALLOWED = [
    "../../etc/passwd",
    "functions.shell",
    "\uff53hell\u202e\u200b",
    "x" * 500,
    "huge_schema",
    "not_object",
    "malformed",
    "bad_prop_name",
    "deep",
    "bad_items",
    "no_schema",
    "union",
    "liar",
    "secret_out",
    "fail_out",
]


def toolset(transport, **kw):
    kw.setdefault("allow", ALLOWED)
    return McpToolSet(McpClient(transport), "evil", **kw)


def received(calls):
    return calls.read_text().split() if calls.exists() else []
