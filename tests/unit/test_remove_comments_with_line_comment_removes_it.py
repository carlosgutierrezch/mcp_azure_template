from mcp_server_azure.tools.common import _remove_sql_comments_and_literals


def test_remove_comments_with_line_comment_removes_it():
    result = _remove_sql_comments_and_literals("SELECT 1 -- esto es linea\nFROM t")

    assert "linea" not in result
    assert "FROM" in result
