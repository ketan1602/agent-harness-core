"""Reference Context: allow-list assembly with an optional token budget."""
from __future__ import annotations


def _tokens(item: object) -> int:
    return len(str(item).split())


class ReferenceContext:
    """Drops fields not on the allow-list, then fits knowledge and memories into a token budget.

    The request is never dropped. Knowledge outranks memories, and priority is strict: once an
    item does not fit, it and everything below it is dropped. Tokens are estimated as
    whitespace-separated words, which is an approximation.
    """

    def __init__(self, allowed_keys: set[str] | frozenset[str],
                 token_budget: int | None = None) -> None:
        self._allowed = set(allowed_keys)
        self._budget = token_budget

    async def assemble(self, request: dict, knowledge: list[dict], memories: list[dict]) -> dict:
        remaining = self._budget
        kept: dict[str, list[dict]] = {"knowledge": [], "memories": []}
        exhausted = False
        for name, items in (("knowledge", knowledge), ("memories", memories)):
            for item in items:
                cost = _tokens(item)
                if exhausted or (remaining is not None and cost > remaining):
                    exhausted = True
                    continue
                kept[name].append(item)
                remaining = None if remaining is None else remaining - cost
        return {"request": {k: v for k, v in request.items() if k in self._allowed},
                **kept,
                "dropped": {"knowledge": len(knowledge) - len(kept["knowledge"]),
                            "memories": len(memories) - len(kept["memories"])}}
