from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_cte_select_returns_query():
    query = "WITH cte AS (SELECT 1 AS x) SELECT x FROM cte"

    result = _validate_read_only_query(query)

    assert result == "WITH cte AS (SELECT 1 AS x) SELECT x FROM cte"
