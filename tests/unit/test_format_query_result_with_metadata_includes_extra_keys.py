import json

from mcp_server_azure.tools.common import _format_query_result


def test_format_query_result_with_metadata_includes_extra_keys():
    result = json.loads(_format_query_result([], truncated=True, max_rows=100))

    assert result["truncated"] is True
    assert result["max_rows"] == 100
