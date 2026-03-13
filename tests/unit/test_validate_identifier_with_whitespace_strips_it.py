from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_whitespace_strips_it():
    assert _validate_identifier("  Users  ") == "Users"
