"""Optional LLM summarization over the provider port. Off by default; see SummarizeConfig."""

from harness_core.kernel.summarize.config import SummarizeConfig
from harness_core.kernel.summarize.summarizer import ProviderSummarizer, derive

__all__ = ["ProviderSummarizer", "SummarizeConfig", "derive"]
