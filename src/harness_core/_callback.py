from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult


class _HarnessMetricsCallback(BaseCallbackHandler):
    """
    LangChain callback that captures token usage across all LLM calls inside
    a LangGraph graph. Passed via config={"callbacks": [cb]} on ainvoke so it
    propagates automatically — agent authors do not need to instrument nodes.

    Ported and simplified from BenchMetricsCallback in harness-langgraph.
    """

    def __init__(self) -> None:
        super().__init__()
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self._llm_starts: dict[str, float] = {}

    def on_chat_model_start(
        self, serialized: dict, messages: list, *, run_id: UUID, **kwargs: Any
    ) -> None:
        self._llm_starts[str(run_id)] = time.monotonic()

    def on_llm_start(
        self, serialized: dict, prompts: list, *, run_id: UUID, **kwargs: Any
    ) -> None:
        if str(run_id) not in self._llm_starts:
            self._llm_starts[str(run_id)] = time.monotonic()

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        self._llm_starts.pop(str(run_id), None)
        for gens in response.generations:
            for gen in gens:
                msg = getattr(gen, "message", None)
                if msg and hasattr(msg, "usage_metadata") and msg.usage_metadata:
                    um = msg.usage_metadata
                    self.prompt_tokens += um.get("input_tokens", 0)
                    self.completion_tokens += um.get("output_tokens", 0)
