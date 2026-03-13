from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_keywords_in_line_comment_passes():
    query = "SELECT 1 -- drop table users\n"

    result = _validate_read_only_query(query)

    assert "SELECT" in result
