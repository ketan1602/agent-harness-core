import pytest

from harness_core.kernel.provider import ConfigError
from harness_core.kernel.summarize import SummarizeConfig


def test_off_by_default():
    c = SummarizeConfig.from_env({})
    assert (c.compaction, c.history, c.max_chars) == (False, False, 600)


def test_switched_on_by_env():
    env = {
        "HARNESS_SUMMARIZE_COMPACTION": "true",
        "HARNESS_SUMMARIZE_HISTORY": "1",
        "HARNESS_SUMMARIZE_MAX_CHARS": "200",
    }
    c = SummarizeConfig.from_env(env)
    assert (c.compaction, c.history, c.max_chars) == (True, True, 200)


@pytest.mark.parametrize(
    "env",
    [
        {"HARNESS_SUMMARIZE_COMPACTION": "maybe"},
        {"HARNESS_SUMMARIZE_HISTORY": "2"},
        {"HARNESS_SUMMARIZE_MAX_CHARS": "abc"},
        {"HARNESS_SUMMARIZE_MAX_CHARS": "5"},
        {"HARNESS_SUMMARIZE_MAX_CHARS": "999999"},
    ],
)
def test_bad_values_are_loud(env):
    with pytest.raises(ConfigError, match="HARNESS_SUMMARIZE"):
        SummarizeConfig.from_env(env)
