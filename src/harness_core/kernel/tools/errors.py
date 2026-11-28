"""Tool failure that is data for the model (returned as an error ToolResult), never a crash."""


class ToolError(Exception):
    pass
