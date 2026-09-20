from harness_core.schemas import HarnessConfig


class CostTracker:
    """Records token usage and cost per node per run."""

    def __init__(self, run_id: str, config: HarnessConfig) -> None:
        self._run_id = run_id
        self._config = config
        self._records: list[dict] = []

    def record(self, node_name: str, input_tokens: int, output_tokens: int) -> None:
        cost = self._calculate_cost(input_tokens, output_tokens)
        self._records.append({
            "node": node_name,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost,
        })

    def total_input_tokens(self) -> int:
        return sum(r["input_tokens"] for r in self._records)

    def total_output_tokens(self) -> int:
        return sum(r["output_tokens"] for r in self._records)

    def total_cost_usd(self) -> float:
        return sum(r["cost_usd"] for r in self._records)

    def breakdown(self) -> list[dict]:
        return self._records.copy()

    def summary(self) -> dict:
        return {
            "total_input_tokens": self.total_input_tokens(),
            "total_output_tokens": self.total_output_tokens(),
            "total_tokens": self.total_input_tokens() + self.total_output_tokens(),
            "total_cost_usd": round(self.total_cost_usd(), 6),
            "breakdown": self.breakdown(),
        }

    def _calculate_cost(self, input_tokens: int, output_tokens: int) -> float:
        input_cost = (input_tokens / 1_000_000) * self._config.input_price_per_m_tokens
        output_cost = (output_tokens / 1_000_000) * self._config.output_price_per_m_tokens
        return round(input_cost + output_cost, 6)
