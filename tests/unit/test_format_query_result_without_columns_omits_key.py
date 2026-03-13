import json

from mcp_server_azure.tools.common import _format_query_result


def test_format_query_result_without_columns_omits_key():
    result = json.loads(_format_query_result([]))

    assert "columns" not in result
