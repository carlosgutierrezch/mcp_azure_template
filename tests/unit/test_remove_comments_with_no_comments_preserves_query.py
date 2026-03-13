from mcp_server_azure.tools.common import _remove_sql_comments_and_literals


def test_remove_comments_with_no_comments_preserves_query():
    query = "SELECT col1, col2 FROM dbo.Users"

    result = _remove_sql_comments_and_literals(query)

    assert "SELECT" in result
    assert "dbo.Users" in result
