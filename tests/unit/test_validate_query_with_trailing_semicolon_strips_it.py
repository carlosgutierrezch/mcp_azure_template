from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_trailing_semicolon_strips_it():
    query = "SELECT TOP 10 * FROM dbo.Users;"

    result = _validate_read_only_query(query)

    assert result == "SELECT TOP 10 * FROM dbo.Users"
