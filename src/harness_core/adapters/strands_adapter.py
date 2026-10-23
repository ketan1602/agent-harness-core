"""Strands Agents: an Agent on the OpenAI model provider with the stub tools."""
from __future__ import annotations

from strands import Agent, tool
from strands.models.openai import OpenAIModel

from harness_core.adapters.capture import choice_from, stub_tools
from harness_core.adapters.seam import Choice, Endpoint


async def decide(system: str, user: str, endpoint: Endpoint) -> Choice:
    calls: list[tuple[str, dict]] = []
    model = OpenAIModel(client_args={"api_key": endpoint.api_key, "base_url": endpoint.base_url},
                        model_id=endpoint.model, params={"temperature": 0.1})
    agent = Agent(model=model, system_prompt=system, tools=[tool(fn) for fn in stub_tools(calls)],
                  callback_handler=None)
    result = await agent.invoke_async(user)
    tokens = int(result.metrics.accumulated_usage.get("totalTokens", 0))
    return choice_from(calls, str(result), tokens)
