from __future__ import annotations

from enum import Enum

from harness_core.logger import get_logger

logger = get_logger(__name__)


class DecisionAuthority(str, Enum):
    """Controls what a given agent instance is authorised to do autonomously.

    ADVISE_ONLY         — output is a recommendation; tool execution is blocked.
    RECOMMEND           — can request human approval for irreversible actions.
    DECIDE_WITHIN_SCOPE — full autonomy within the boundaries defined by allowed_tools.

    Authority is enforced at two points:
      1. ToolRegistry.dispatch() — blocks tool execution when authority is insufficient.
      2. Audit trail — every run records the authority level for auditability.
    """

    ADVISE_ONLY = "advise_only"
    RECOMMEND = "recommend"
    DECIDE_WITHIN_SCOPE = "decide_within_scope"


class AuthorityViolationError(Exception):
    pass


_AUTHORITY_RANK: dict[DecisionAuthority, int] = {
    DecisionAuthority.ADVISE_ONLY: 0,
    DecisionAuthority.RECOMMEND: 1,
    DecisionAuthority.DECIDE_WITHIN_SCOPE: 2,
}


def authority_guard(
    agent_authority: DecisionAuthority,
    required: DecisionAuthority,
    action: str,
) -> None:
    """Raise AuthorityViolationError if agent_authority < required for action."""
    if _AUTHORITY_RANK[agent_authority] < _AUTHORITY_RANK[required]:
        raise AuthorityViolationError(
            f"Action '{action}' requires '{required.value}' authority "
            f"but agent has '{agent_authority.value}'"
        )
    logger.info("authority_granted", action=action, authority=agent_authority.value)
