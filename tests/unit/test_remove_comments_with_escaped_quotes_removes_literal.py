from mcp_server_azure.tools.common import _remove_sql_comments_and_literals


def test_remove_comments_with_escaped_quotes_removes_literal():
    result = _remove_sql_comments_and_literals("SELECT 'it''s a test'")

    assert "test" not in result
