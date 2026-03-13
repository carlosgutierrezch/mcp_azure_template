from mcp_server_azure.tools.common import _remove_sql_comments_and_literals


def test_remove_comments_with_string_literal_removes_it():
    result = _remove_sql_comments_and_literals("SELECT 'delete from users' AS x")

    assert "delete" not in result
    assert "SELECT" in result
