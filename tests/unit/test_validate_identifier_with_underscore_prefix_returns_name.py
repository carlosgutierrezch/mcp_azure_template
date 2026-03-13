from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_underscore_prefix_returns_name():
    assert _validate_identifier("_temp") == "_temp"
