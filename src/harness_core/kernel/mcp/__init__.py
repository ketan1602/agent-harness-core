"""A vendor-neutral, synchronous Model Context Protocol client for the kernel. Implements the tools
feature only (initialize, tools/list, tools/call) over stdio and streamable HTTP; resources, prompts,
sampling, roots and elicitation are not implemented and the client offers none of those capabilities."""

from harness_core.kernel.mcp.client import McpClient
from harness_core.kernel.mcp.errors import McpError
from harness_core.kernel.mcp.http_transport import HttpTransport
from harness_core.kernel.mcp.limits import McpLimits
from harness_core.kernel.mcp.stdio import StdioTransport
from harness_core.kernel.mcp.tool import McpTool
from harness_core.kernel.mcp.toolset import McpToolSet, ToolNameCollision
from harness_core.kernel.mcp.transport import LATEST_VERSION, SUPPORTED_VERSIONS, Transport

__all__ = [
    "LATEST_VERSION",
    "SUPPORTED_VERSIONS",
    "HttpTransport",
    "McpClient",
    "McpError",
    "McpLimits",
    "McpTool",
    "McpToolSet",
    "StdioTransport",
    "ToolNameCollision",
    "Transport",
]
