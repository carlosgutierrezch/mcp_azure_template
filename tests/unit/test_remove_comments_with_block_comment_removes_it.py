from mcp_server_azure.tools.common import _remove_sql_comments_and_literals


def test_remove_comments_with_block_comment_removes_it():
    result = _remove_sql_comments_and_literals("SELECT /* esto es un comentario */ 1")

    assert "comentario" not in result
    assert "SELECT" in result
