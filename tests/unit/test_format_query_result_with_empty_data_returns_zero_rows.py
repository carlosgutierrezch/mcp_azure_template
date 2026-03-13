import json

from mcp_server_azure.tools.common import _format_query_result


def test_format_query_result_with_empty_data_returns_zero_rows():
    result = json.loads(_format_query_result([]))

    assert result["rows"] == 0
    assert result["data"] == []
