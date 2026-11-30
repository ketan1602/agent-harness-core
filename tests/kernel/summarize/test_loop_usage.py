from harness_core.kernel.context import Compactor
from harness_core.kernel.loop.hooks import RunHooks
from harness_core.kernel.loop.limits import Limits
from harness_core.kernel.loop.result import RunResult
from harness_core.kernel.summarize import ProviderSummarizer
from tests.kernel.summarize.test_summarizer import FakeProvider, msgs


class Tr:
    seq = 0

    def emit(self, *a, **k): ...
    def count(self, *a, **k): ...


def test_summarizer_usage_lands_in_run_result():
    c = Compactor(
        threshold_tokens=100, keep_recent=2, summarizer=ProviderSummarizer(FakeProvider(), 100)
    )
    res = RunResult("r1", "stopped", "")
    res.messages.extend(msgs())
    RunHooks(Tr(), Limits(), c, None).before_model(res)
    assert res.tokens_in > 0 and res.tokens_out > 0 and res.cost > 0
