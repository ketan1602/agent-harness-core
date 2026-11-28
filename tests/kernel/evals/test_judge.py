import json
import subprocess
import sys
from dataclasses import dataclass, field

import pytest

from harness_core.kernel.evals import Budget, EvalHarness, Reply, Target, parse
from harness_core.kernel.evals.fakes import FakeAgent
from harness_core.kernel.evals.judge import ChatJudge
from harness_core.kernel.evals.prompt_agent import PromptAgent


@dataclass
class Done:
    message: dict
    finish_reason: str = "stop"
    tokens_in: int = 7
    tokens_out: int = 3


@dataclass
class ScriptedChat:
    """Test double for an injected chat client; returns canned completions."""

    done: Done
    model: str = "judge-model"
    seen: list = field(default_factory=list)

    def complete(self, messages, max_tokens=0, **extra):
        self.seen.append(messages)
        return self.done


def _case():
    return parse(
        {"name": "suite-x", "cases": [{"id": "c1", "prompt": "q", "expect": {"rubric": "r"}}]}
    )


def grade(content):
    chat = ScriptedChat(Done({"content": content}))
    return ChatJudge(chat).grade("be kind", _case().cases[0], Reply("hello"))


def test_judge_parses_verdict_and_tokens():
    v = grade(json.dumps({"passed": True, "reason": "kind"}))
    assert (v.passed, v.reason, v.tokens_in, v.tokens_out) == (True, "kind", 7, 3)


@pytest.mark.parametrize("content", ["not json", "{}", json.dumps([1])])
def test_judge_non_json_verdict_raises(content):
    with pytest.raises(ValueError, match="not the expected JSON"):
        grade(content)


def test_judge_non_bool_passed_raises():
    with pytest.raises(TypeError, match="true or false"):
        grade(json.dumps({"passed": "yes"}))


def test_judge_unparseable_verdict_is_error_in_harness():
    judge = ChatJudge(ScriptedChat(Done({"content": "nope"})))
    target = Target("a", "1", "agent-model", FakeAgent({"c1": Reply("x")}))
    result = EvalHarness(judge, Budget(1000, 1.0)).run(_case(), target, "t")[0]
    assert result.outcome == "error"


def test_judge_model_comes_from_client_or_argument_and_must_be_known():
    assert ChatJudge(ScriptedChat(Done({}), model="m1")).model == "m1"
    assert ChatJudge(ScriptedChat(Done({}), model="m1"), model="m2").model == "m2"
    with pytest.raises(ValueError, match="judge model unknown"):
        ChatJudge(object())  # type: ignore[arg-type]


def test_judge_with_same_model_as_agent_is_rejected_by_harness():
    judge = ChatJudge(ScriptedChat(Done({}), model="same"))
    target = Target("a", "1", "same", FakeAgent({"c1": Reply("x")}))
    with pytest.raises(ValueError, match="must differ"):
        EvalHarness(judge, Budget(1000, 1.0)).run(_case(), target, "t")


def test_prompt_agent_maps_completion_to_reply():
    msg = {"content": "hi", "tool_calls": [{"function": {"name": "lookup"}}]}
    reply = PromptAgent(ScriptedChat(Done(msg)), "sys").respond(_case().cases[0])
    assert (reply.text, reply.tool_calls, reply.refused) == ("hi", ("lookup",), False)
    assert (reply.tokens_in, reply.tokens_out) == (7, 3)


@pytest.mark.parametrize(
    "done",
    [Done({"refusal": "no"}), Done({"content": ""}, finish_reason="content_filter")],
)
def test_prompt_agent_refusal_signals(done):
    assert PromptAgent(ScriptedChat(done), "sys").respond(_case().cases[0]).refused is True


def test_package_imports_without_provider():
    code = (
        "import sys; sys.modules['harness_core.kernel.provider'] = None; "
        "import harness_core.kernel.evals, harness_core.kernel.evals.judge, "
        "harness_core.kernel.evals.prompt_agent, harness_core.kernel.evals.gate"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stderr
