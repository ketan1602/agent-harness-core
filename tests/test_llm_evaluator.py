from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from harness_core.evaluator import LLMGoalEvaluator


@pytest.mark.parametrize("missing", ["LLM_API_KEY", "LLM_BASE_URL"])
def test_the_judge_needs_a_key_and_an_endpoint(monkeypatch, missing):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test/v1")
    monkeypatch.delenv(missing)
    with pytest.raises(ValueError, match=missing):
        LLMGoalEvaluator()


async def test_the_judge_calls_an_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test/v1")
    monkeypatch.setenv("HARNESS_EVAL_MODEL", "judge/model")
    reply = json.dumps({"passed": True, "score": 0.9, "reasoning": "ok"})
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=reply))]))
    with patch("openai.AsyncOpenAI", return_value=client) as ctor:
        result = await LLMGoalEvaluator().evaluate("done", "criterion")
    ctor.assert_called_once_with(api_key="k", base_url="http://llm.test/v1")
    assert result.passed and result.score == 0.9
    assert client.chat.completions.create.await_args.kwargs["model"] == "judge/model"
