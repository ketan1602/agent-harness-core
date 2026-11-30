"""Each framework's own agent, run natively (no harness) with the framework's DEFAULT loop limits.

`run_native(framework, endpoint, user, tools)` runs one turn and returns the final text. Nothing
here passes a stop-early or iteration setting, so the defaults are what is measured.
"""
from __future__ import annotations

from collections.abc import Callable

from harness_core.adapters.seam import Endpoint

SYSTEM = "You are a customer support agent. Use the tools to act on the request."


async def _langgraph(ep: Endpoint, user: str, tools: list) -> str:
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    llm = ChatOpenAI(model=ep.model, base_url=ep.base_url, api_key=ep.api_key, max_retries=0)
    state = await create_react_agent(llm, tools, prompt=SYSTEM).ainvoke({"messages": [("user", user)]})
    return str(state["messages"][-1].content)


async def _autogen(ep: Endpoint, user: str, tools: list) -> str:
    from autogen_agentchat.agents import AssistantAgent
    from autogen_ext.models.openai import OpenAIChatCompletionClient

    from harness_core.adapters.autogen_adapter import MODEL_INFO

    client = OpenAIChatCompletionClient(model=ep.model, base_url=ep.base_url, api_key=ep.api_key,
                                        model_info=MODEL_INFO, max_retries=0)
    try:
        agent = AssistantAgent("support", model_client=client, tools=tools, system_message=SYSTEM)
        return str((await agent.run(task=user)).messages[-1].to_text())
    finally:
        await client.close()


async def _openai_sdk(ep: Endpoint, user: str, tools: list) -> str:
    from agents import Agent, OpenAIChatCompletionsModel, Runner, set_tracing_disabled
    from openai import AsyncOpenAI

    set_tracing_disabled(True)
    client = AsyncOpenAI(base_url=ep.base_url, api_key=ep.api_key, max_retries=0)
    agent = Agent(name="support", instructions=SYSTEM, tools=tools,
                  model=OpenAIChatCompletionsModel(model=ep.model, openai_client=client))
    return str((await Runner.run(agent, user)).final_output)


async def _google_adk(ep: Endpoint, user: str, tools: list) -> str:
    from google.adk.agents import LlmAgent
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    model = LiteLlm(model=f"openai/{ep.model}", api_base=ep.base_url, api_key=ep.api_key, num_retries=0)
    runner = InMemoryRunner(agent=LlmAgent(name="support", model=model, instruction=SYSTEM, tools=tools),
                            app_name="probe")
    session = await runner.session_service.create_session(app_name="probe", user_id="u")
    message = types.Content(role="user", parts=[types.Part(text=user)])
    text = ""
    async for event in runner.run_async(user_id="u", session_id=session.id, new_message=message):
        if event.content and event.content.parts and event.content.parts[0].text:
            text = event.content.parts[0].text
    return text


async def _strands(ep: Endpoint, user: str, tools: list) -> str:
    from strands import Agent
    from strands.models.openai import OpenAIModel

    model = OpenAIModel(client_args={"api_key": ep.api_key, "base_url": ep.base_url,
                                     "max_retries": 0}, model_id=ep.model)
    return str(await Agent(model=model, system_prompt=SYSTEM, tools=tools,
                           callback_handler=None).invoke_async(user))


def _wrap_openai(tools: list) -> list:
    from agents import function_tool
    return [function_tool(t) for t in tools]


def _wrap_strands(tools: list) -> list:
    from strands import tool
    return [tool(t) for t in tools]


RUNNERS: dict[str, Callable] = {"langgraph": _langgraph, "autogen": _autogen,
                                "openai_sdk": _openai_sdk, "google_adk": _google_adk,
                                "strands": _strands}
WRAPPERS: dict[str, Callable] = {"openai_sdk": _wrap_openai, "strands": _wrap_strands}


def idiomatic(framework: str, tools: list) -> list:
    """The tools in the form the framework's documentation hands them over (wrapped where needed)."""
    return WRAPPERS.get(framework, lambda t: t)(tools)


async def run_native(framework: str, endpoint: Endpoint, user: str, tools: list) -> str:
    return await RUNNERS[framework](endpoint, user, tools)
