from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_alphanumeric_returns_name():
    assert _validate_identifier("Table123") == "Table123"
