"""Every adapter is held to one contract, so the swap is a fair one.

An adapter runs the framework's own default agent loop with the shared prompt and the shared stub
tools, and returns the first tool call. It does not tune loop length for its framework: the harness
bounds the loop, identically for everyone. Any difference between frameworks must come from the
frameworks, not from how an adapter was configured.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from harness_core.adapters.registry import ADAPTERS

FORBIDDEN = {
    "stop-early or tool-choice tuning": r"stop_on_first_tool|tool_use_behavior|reflect_on_tool_use|tool_choice",
    "iteration or turn limits": r"max_turns|max_tool_iterations|max_iterations|recursion_limit|max_steps",
    "hand-built loop control": r"add_edge|set_entry_point|StateGraph",
    "per-framework prompts": r"SYSTEM_PROMPT|instructions=\"|system_message=\"",
}


def source(framework: str) -> str:
    return Path(importlib.util.find_spec(ADAPTERS[framework]).origin).read_text()


@pytest.mark.parametrize("framework", sorted(ADAPTERS))
@pytest.mark.parametrize("rule", sorted(FORBIDDEN))
def test_no_adapter_tunes_its_frameworks_loop(framework, rule):
    assert not re.search(FORBIDDEN[rule], source(framework)), f"{framework} breaks the contract: {rule}"


@pytest.mark.parametrize("framework", sorted(ADAPTERS))
def test_every_adapter_uses_the_shared_stub_tools_and_the_prompt_it_is_given(framework):
    text = source(framework)
    assert "stub_tools" in text
    assert "def decide(system: str, user: str, endpoint: Endpoint)" in text
    assert re.search(r"\bsystem\b", text.split("def decide", 1)[1])


@pytest.mark.parametrize("framework", sorted(ADAPTERS))
def test_every_adapter_takes_its_answer_from_the_same_place(framework):
    assert "choice_from" in source(framework) or "Choice(" in source(framework)
