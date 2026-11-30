"""Google ADK: an LlmAgent on LiteLLM, run once through the in-memory runner."""
from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.genai import types

from harness_core.adapters.capture import choice_from, stub_tools
from harness_core.adapters.seam import Choice, Endpoint

APP, USER = "support-app", "customer"


async def decide(system: str, user: str, endpoint: Endpoint) -> Choice:
    calls: list[tuple[str, dict]] = []
    model = LiteLlm(model=f"openai/{endpoint.model}", api_base=endpoint.base_url,
                    api_key=endpoint.api_key, temperature=0.1)
    agent = LlmAgent(name="support", model=model, instruction=system, tools=stub_tools(calls))
    runner = InMemoryRunner(agent=agent, app_name=APP)
    session = await runner.session_service.create_session(app_name=APP, user_id=USER)
    message = types.Content(role="user", parts=[types.Part(text=user)])
    tokens, text = 0, None
    async for event in runner.run_async(user_id=USER, session_id=session.id, new_message=message):
        if event.usage_metadata:
            tokens += event.usage_metadata.total_token_count or 0
        if event.content and event.content.parts:
            # A reasoning model sends its reasoning and its answer as separate text parts.
            text = "".join(p.text for p in event.content.parts if p.text) or text
    return choice_from(calls, text, tokens)
