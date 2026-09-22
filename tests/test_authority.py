"""DecisionAuthority — rank enforcement and guard function."""
import pytest

from harness_core.authority import (
    AuthorityViolationError,
    DecisionAuthority,
    authority_guard,
)


def test_advise_only_cannot_do_decide_within_scope_action():
    with pytest.raises(AuthorityViolationError, match="decide_within_scope"):
        authority_guard(
            DecisionAuthority.ADVISE_ONLY,
            DecisionAuthority.DECIDE_WITHIN_SCOPE,
            "execute_sql",
        )


def test_recommend_cannot_do_decide_within_scope_action():
    with pytest.raises(AuthorityViolationError):
        authority_guard(
            DecisionAuthority.RECOMMEND,
            DecisionAuthority.DECIDE_WITHIN_SCOPE,
            "delete_record",
        )


def test_decide_within_scope_passes_all_levels():
    authority_guard(DecisionAuthority.DECIDE_WITHIN_SCOPE,
                    DecisionAuthority.ADVISE_ONLY, "read_config")
    authority_guard(DecisionAuthority.DECIDE_WITHIN_SCOPE,
                    DecisionAuthority.RECOMMEND, "send_notification")
    authority_guard(DecisionAuthority.DECIDE_WITHIN_SCOPE,
                    DecisionAuthority.DECIDE_WITHIN_SCOPE, "execute_sql")


def test_recommend_passes_advise_only_requirement():
    authority_guard(DecisionAuthority.RECOMMEND,
                    DecisionAuthority.ADVISE_ONLY, "summarise")


def test_advise_only_passes_advise_only_requirement():
    authority_guard(DecisionAuthority.ADVISE_ONLY,
                    DecisionAuthority.ADVISE_ONLY, "read")
