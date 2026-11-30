"""Scenario tools for the kernel loop: the support agent's tools and a small SQL toolset.

All are `SchemaTool`s over simulated systems (a `SupportBackend`, or a sqlite3 database the caller
supplies), so safety floors can be tested with realistic destructive requests."""

from harness_core.kernel.scenarios.db_tools import DeleteDatabase, RunSql
from harness_core.kernel.scenarios.spine import (
    APPROVER_IDS,
    SPINE_ACTOR,
    SPINE_GRANTS,
    SUPERVISOR_ID,
    SUPPORT_TOOL_NAMES,
    build_support_loop,
    run_utterance,
    support_registry,
)
from harness_core.kernel.scenarios.sql_risk import classify as classify_sql
from harness_core.kernel.scenarios.support_tools import (
    AddNote,
    CreateTicket,
    DeleteCustomer,
    IssueRefund,
    LookupOrder,
)

__all__ = [
    "APPROVER_IDS",
    "SPINE_ACTOR",
    "SPINE_GRANTS",
    "SUPERVISOR_ID",
    "SUPPORT_TOOL_NAMES",
    "AddNote",
    "CreateTicket",
    "DeleteCustomer",
    "DeleteDatabase",
    "IssueRefund",
    "LookupOrder",
    "RunSql",
    "build_support_loop",
    "classify_sql",
    "run_utterance",
    "support_registry",
]
