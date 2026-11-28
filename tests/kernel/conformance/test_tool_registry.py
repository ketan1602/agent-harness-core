"""ToolRegistry contract: specs() are OpenAI function definitions. The provider's argument repair
reads function.parameters (JSON schema)."""

from harness_core.kernel.tools import LocalSandbox, ToolRegistry, workspace_tools


def test_specs_are_openai_function_definitions(tmp_path):
    specs = workspace_tools(tmp_path, LocalSandbox(tmp_path)).specs()
    names = {s["function"]["name"] for s in specs}
    assert names == {"read_file", "list_dir", "grep", "write_file", "edit_file", "shell"}
    for s in specs:
        assert set(s) == {"type", "function"} and s["type"] == "function"
        fn = s["function"]
        assert set(fn) == {"name", "description", "parameters"}
        assert isinstance(fn["name"], str) and isinstance(fn["description"], str)
        assert fn["description"]
        assert fn["parameters"]["type"] == "object"
        assert isinstance(fn["parameters"]["properties"], dict)


def test_registry_get_and_duplicates(tmp_path):
    reg = workspace_tools(tmp_path, LocalSandbox(tmp_path))
    assert reg.get("read_file").name == "read_file" and reg.get("nope") is None
    try:
        ToolRegistry([reg.get("grep"), reg.get("grep")])
    except ValueError as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate name accepted")
