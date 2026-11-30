"""OpenAI Agents SDK: an Agent on the chat-completions model, with its default loop."""
from __future__ import annotations

from agents import (
    Agent,
    OpenAIChatCompletionsModel,
    Runner,
    function_tool,
    set_tracing_disabled,
)
from openai import AsyncOpenAI

from harness_core.adapters.capture import choice_from, stub_tools
from harness_core.adapters.seam import Choice, Endpoint


async def decide(system: str, user: str, endpoint: Endpoint) -> Choice:
    set_tracing_disabled(True)
    calls: list[tuple[str, dict]] = []
    client = AsyncOpenAI(base_url=endpoint.base_url, api_key=endpoint.api_key)
    agent = Agent(
        name="support", instructions=system,
        model=OpenAIChatCompletionsModel(model=endpoint.model, openai_client=client),
        tools=[function_tool(fn) for fn in stub_tools(calls)])
    result = await Runner.run(agent, user)
    tokens = result.context_wrapper.usage.total_tokens
    return choice_from(calls, str(result.final_output), tokens)
