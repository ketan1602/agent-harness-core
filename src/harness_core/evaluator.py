from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from harness_core.logger import get_logger

logger = get_logger(__name__)

_JUDGE_SYSTEM = (
    "You are an objective evaluator. Given a completion criterion and agent output, "
    "assess whether the output satisfies the criterion. "
    'Respond ONLY with valid JSON — no markdown fences: '
    '{"passed": bool, "score": 0.0-1.0, "reasoning": "one sentence"}'
)


def _strip_markdown(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    return text.strip()


@dataclass
class EvalResult:
    passed: bool
    score: float | None
    reasoning: str
    skipped: bool = False

    def as_dict(self) -> dict:
        return {
            "passed": self.passed,
            "score": self.score,
            "reasoning": self.reasoning,
            "skipped": self.skipped,
        }


class GoalEvaluatorBase(ABC):
    @abstractmethod
    async def evaluate(self, output: str, criterion: str) -> EvalResult: ...


class NullGoalEvaluator(GoalEvaluatorBase):
    async def evaluate(self, output: str, criterion: str) -> EvalResult:
        return EvalResult(
            passed=True, score=None,
            reasoning="no evaluator configured", skipped=True,
        )


class LLMGoalEvaluator(GoalEvaluatorBase):
    """Calls an AI Refinery judge LLM to evaluate whether output satisfies done_when.

    Reads AIREFINERY_API_KEY from env (required).
    Reads HARNESS_EVAL_MODEL, falls back to AIR_MODEL.
    """

    def __init__(self) -> None:
        api_key = os.environ.get("AIREFINERY_API_KEY", "")
        if not api_key:
            raise ValueError("AIREFINERY_API_KEY must be set to use LLMGoalEvaluator")
        self._api_key = api_key
        self._model = (
            os.environ.get("HARNESS_EVAL_MODEL")
            or os.environ.get("AIR_MODEL", "openai/gpt-oss-120b")
        )

    async def evaluate(self, output: str, criterion: str) -> EvalResult:
        from air import AsyncAIRefinery  # lazy — avoids import-time API key check
        client = AsyncAIRefinery(api_key=self._api_key)
        user_msg = f"Completion criterion:\n{criterion}\n\nAgent output:\n{output}"
        try:
            response = await client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": _JUDGE_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.0,
            )
            raw = _strip_markdown(response.choices[0].message.content)
            data = json.loads(raw)
            result = EvalResult(
                passed=bool(data.get("passed", False)),
                score=float(data.get("score", 0.0)),
                reasoning=str(data.get("reasoning", "")),
            )
            logger.info("goal_eval_complete", passed=result.passed, score=result.score,
                        criterion=criterion[:80])
            return result
        except Exception as exc:  # noqa: BLE001
            logger.warning("goal_eval_failed", error=str(exc))
            return EvalResult(passed=False, score=None, reasoning=f"eval error: {exc}")
