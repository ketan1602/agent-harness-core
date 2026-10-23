"""LangGraph: the prebuilt tool-calling agent, with its default loop, on a chat model."""
from __future__ import annotations

from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from harness_core.adapters.capture import choice_from, stub_tools
from harness_core.adapters.seam import Choice, Endpoint


async def decide(system: str, user: str, endpoint: Endpoint) -> Choice:
    calls: list[tuple[str, dict]] = []
    llm = ChatOpenAI(model=endpoint.model, base_url=endpoint.base_url, api_key=endpoint.api_key,
                     temperature=0.1)
    agent = create_react_agent(llm, stub_tools(calls), prompt=system)
    state = await agent.ainvoke({"messages": [("user", user)]})
    messages = state["messages"]
    tokens = sum(int((m.usage_metadata or {}).get("total_tokens", 0))
                 for m in messages if getattr(m, "usage_metadata", None))
    return choice_from(calls, str(messages[-1].content), tokens)
