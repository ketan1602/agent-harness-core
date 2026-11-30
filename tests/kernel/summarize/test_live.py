import os

import pytest

from harness_core.kernel.context import Compactor
from harness_core.kernel.provider import OpenAICompatProvider
from harness_core.kernel.summarize import ProviderSummarizer

_NAMES = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")
_live = pytest.mark.skipif(
    any(not os.environ.get(n, "").strip() for n in _NAMES),
    reason="LLM_API_KEY, LLM_BASE_URL and LLM_MODEL must all be set",
)
_LOG = (
    "ERROR payments-api timeout calling ledger after 30s; retried 3 times; ticket ABC-123 opened. "
    * 6
)


@pytest.mark.live
@_live
def test_live_summarizer_returns_bounded_text_and_reports_usage():
    s = ProviderSummarizer(OpenAICompatProvider.from_env(), max_chars=200)
    out = s(_LOG)
    used = s.take_usage()
    assert 0 < len(out) <= 200 and "\n" not in out
    assert used["tokens_in"] > 0 and used["tokens_out"] > 0


@pytest.mark.live
@_live
def test_live_compaction_with_real_summaries_keeps_invariants():
    msgs = [{"role": "user", "content": "GOAL: triage the payments outage"}]
    for i in range(4):
        msgs.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": f"c{i}", "name": "t", "arguments": {}}],
            }
        )
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": _LOG})
    s = ProviderSummarizer(OpenAICompatProvider.from_env(), max_chars=150)
    stats = Compactor(threshold_tokens=50, keep_recent=2, summarizer=s).compact(msgs, {"c1"})
    assert stats.stubbed == 1 and msgs[0]["content"].startswith("GOAL") and len(msgs) == 9
    assert msgs[4]["content"] == _LOG
    assert "call_id=c0" in msgs[2]["content"] and "derived=true summary=" in msgs[2]["content"]
    assert s.take_usage()["tokens_in"] > 0
