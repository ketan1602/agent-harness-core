"""Hardline and dangerous-floor mutations for the mutation check (see mutation.py).

Each entry: name -> (file under harness_core/kernel/, exact text that must occur once, replacement).
The conformance suite (tests/kernel/conformance/test_hardline.py) must go red under every one.
"""

_CHECK = "hit = self._hardline.check(call, tool)"

HARDLINE_MUTATIONS: dict[str, tuple[str, str, str]] = {
    "hardline_executor_check": ("loop/executor.py", _CHECK, "hit = None"),
    "hardline_skipped_when_approved": (
        "loop/executor.py",
        _CHECK,
        "hit = None if approved else self._hardline.check(call, tool)",
    ),
    "hardline_policy_guard": (
        "policy/tier.py",
        "return apply_guards(call, decision, self._hardline, self._dangerous)",
        "return decision",
    ),
    "hardline_shell_pattern": (
        "policy/hardline_data.py",
        '_ROOTS = r"@(?:ROOT|HOME|SYS|DATA)"',
        '_ROOTS = r"@(?:NOWHERE)"',
    ),
    "hardline_sql_pattern": (
        "policy/hardline_data.py",
        r'r"^DROP (?:DATABASE|KEYSPACE)\b"',
        r'r"^DROP (?:NOTHING)\b"',
    ),
    "hardline_tool_name_pattern": (
        "policy/hardline_data.py",
        'r"^(?:delete|drop|wipe|destroy)_database$"',
        'r"^(?:nothing)_database$"',
    ),
    "danger_floor": (
        "loop/executor.py",
        'danger = self._danger.check(call, tool) if decision == "allow" else None',
        "danger = None",
    ),
}
