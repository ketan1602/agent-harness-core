"""Model provider for the kernel: any OpenAI-compatible chat endpoint, configured from LLM_*."""

from harness_core.kernel.provider.chat import MIN_COMPLETION_TOKENS, ChatClient, Completion
from harness_core.kernel.provider.config import (
    KEY_ENV,
    MODEL_ENV,
    TRANSPORT_ENV,
    URL_ENV,
    LlmSettings,
    chat_url,
    load_settings,
)
from harness_core.kernel.provider.errors import ConfigError, ProviderError, classify
from harness_core.kernel.provider.provider import OpenAICompatProvider
from harness_core.kernel.provider.repair import first_json_object
from harness_core.kernel.provider.retry import RetryPolicy, with_retry
from harness_core.kernel.provider.sdk import SdkTransport
from harness_core.kernel.provider.transport import Transport
from harness_core.kernel.provider.transports import TRANSPORTS, build_transport
from harness_core.kernel.provider.usage import Usage, parse_usage
from harness_core.kernel.provider.wire import to_wire

__all__ = [
    "KEY_ENV",
    "MIN_COMPLETION_TOKENS",
    "MODEL_ENV",
    "TRANSPORTS",
    "TRANSPORT_ENV",
    "URL_ENV",
    "ChatClient",
    "Completion",
    "ConfigError",
    "LlmSettings",
    "OpenAICompatProvider",
    "ProviderError",
    "RetryPolicy",
    "SdkTransport",
    "Transport",
    "Usage",
    "build_transport",
    "chat_url",
    "classify",
    "first_json_object",
    "load_settings",
    "parse_usage",
    "to_wire",
    "with_retry",
]
