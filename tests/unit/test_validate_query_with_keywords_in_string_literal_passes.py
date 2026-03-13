from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_keywords_in_string_literal_passes():
    query = "SELECT 'delete from users' AS note"

    result = _validate_read_only_query(query)

    assert result == "SELECT 'delete from users' AS note"
