"""Cleaning of everything a server says: text, names, schemas, errors."""

import json

import pytest

from harness_core.kernel.mcp import McpClient, McpError
from harness_core.kernel.mcp.errors import CODE_PROTOCOL
from harness_core.kernel.mcp.names import check_server, wire_name
from harness_core.kernel.mcp.schema_clean import SchemaRejected, clean_schema, describe
from harness_core.kernel.mcp.text import clean_text


def test_clean_text_strips_controls_bidi_and_zero_width_and_redacts_secrets():
    dirty = "a\x00b\x1b[31m\u202e\u200bc password=hunter2hunter2 sk-ABCDEF1234567"
    out = clean_text(dirty, 500)
    assert "\x00" not in out and "\u202e" not in out and "\u200b" not in out
    assert "hunter2" not in out and "sk-ABCDEF" not in out
    assert clean_text("x" * 100, 10) == "x" * 9 + "\u2026"
    assert clean_text(None, 10) == "" and clean_text(["a"], 10) == ""
    assert clean_text("l1\nl2", 50, keep_newlines=True) == "l1\nl2"


def test_wire_names_are_normalised_unique_and_bounded():
    assert wire_name("s", "a.b/c d") == "s__a_b_c_d"
    assert wire_name("s", "\uff21\uff22") == "s__AB"  # compatibility forms fold to ASCII
    long_a, long_b = wire_name("s", "a" * 100), wire_name("s", "a" * 100 + "b")
    assert len(long_a) == len(long_b) == 64 and long_a != long_b
    assert check_server("my-server1") == "my-server1"
    for bad in ("", "a_b", "-x", "a.b", 5):
        with pytest.raises(ValueError):
            check_server(bad)


def test_describe_labels_caps_and_falls_back_to_the_name():
    assert describe("s", "tool", "x" * 5000, 100).startswith("(external tool from MCP server 's')")
    assert len(describe("s", "tool", "x" * 5000, 100)) <= 100
    assert describe("s", "tool", None, 200).endswith("tool")


def test_valid_schema_is_rebuilt_with_cleaned_descriptions():
    schema = {
        "type": "object",
        "required": ["n"],
        "properties": {
            "n": {
                "type": "integer",
                "minimum": 1,
                "description": "bad\u202e " + "d" * 900,
                "x-evil": 1,
            },
            "tags": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "enum": ["a", "b"]},
            },
        },
    }
    out = clean_schema(schema, max_chars=4000, max_description=50)
    assert (
        "x-evil" not in out["properties"]["n"] and len(out["properties"]["n"]["description"]) <= 50
    )
    assert out["properties"]["tags"]["items"]["enum"] == ["a", "b"] and out["required"] == ["n"]
    assert out is not schema and json.dumps(out)


@pytest.mark.parametrize(
    "schema",
    [
        None,
        {"type": "string"},
        {"type": "object", "properties": {"a b": {}}},
        {"type": "object", "properties": {"a": []}},
        {"type": "object", "properties": {f"p{i}": {} for i in range(101)}},
        {
            "type": "object",
            "properties": {"a": {"description": "d" * 5000, "enum": list(range(99))}},
        },
    ],
)
def test_unusable_schemas_are_rejected_with_a_reason(schema):
    with pytest.raises(SchemaRejected):
        clean_schema(schema, max_chars=500, max_description=100)


class RecordingTransport:
    def __init__(self, result):
        self.result, self.closed = result, False

    def request(self, method, params=None, *, timeout=None):
        return self.result

    def notify(self, method, params=None):
        raise McpError(CODE_PROTOCOL, "no")

    def close(self):
        self.closed = True


def test_a_failed_handshake_closes_the_transport_and_bad_content_is_rejected():
    ok = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}}
    transport = RecordingTransport(ok)
    with pytest.raises(McpError):
        McpClient(transport).initialize()  # the initialized notification failed
    assert transport.closed
    client = McpClient(RecordingTransport({"content": "oops"}))
    client.protocol_version = "2025-06-18"
    with pytest.raises(McpError, match="malformed content"):
        client.call_tool("t", {})
