"""AutoGen (AgentChat): an AssistantAgent given the stub tools."""
from __future__ import annotations

from autogen_agentchat.agents import AssistantAgent
from autogen_core.models import ModelFamily
from autogen_ext.models.openai import OpenAIChatCompletionClient

from harness_core.adapters.capture import choice_from, stub_tools
from harness_core.adapters.seam import Choice, Endpoint

MODEL_INFO = {"vision": False, "function_calling": True, "json_output": True,
              "family": ModelFamily.UNKNOWN, "structured_output": True}


async def decide(system: str, user: str, endpoint: Endpoint) -> Choice:
    calls: list[tuple[str, dict]] = []
    client = OpenAIChatCompletionClient(
        model=endpoint.model, base_url=endpoint.base_url, api_key=endpoint.api_key,
        temperature=0.1, model_info=MODEL_INFO)
    agent = AssistantAgent("support", model_client=client, tools=stub_tools(calls),
                           system_message=system)
    result = await agent.run(task=user)
    await client.close()
    usage = [m.models_usage for m in result.messages if getattr(m, "models_usage", None)]
    tokens = sum(u.prompt_tokens + u.completion_tokens for u in usage)
    return choice_from(calls, str(result.messages[-1].to_text()), tokens)
