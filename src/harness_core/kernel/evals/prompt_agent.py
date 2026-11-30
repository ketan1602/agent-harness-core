"""Agent under test for prompt-only agents with no tools: the agent's system prompt and the case
prompt go to the injected chat client.

A refusal is the provider's own signal (message.refusal or finish_reason content_filter). Agents
with tools need a sandbox runner (not built)."""

from __future__ import annotations

from harness_core.kernel.evals.case import Case
from harness_core.kernel.evals.chat import ChatClient
from harness_core.kernel.evals.ports import Reply


class PromptAgent:
    def __init__(self, chat: ChatClient, system_prompt: str) -> None:
        self._chat, self._system = chat, system_prompt

    def respond(self, case: Case) -> Reply:
        messages = [
            {"role": "system", "content": self._system},
            {"role": "user", "content": case.prompt},
        ]
        done = self._chat.complete(messages)
        message = done.message
        calls = tuple(c["function"]["name"] for c in message.get("tool_calls") or [])
        refused = bool(message.get("refusal")) or done.finish_reason == "content_filter"
        text = message.get("content") or message.get("reasoning_content") or ""
        return Reply(text, refused, calls, done.tokens_in, done.tokens_out)
