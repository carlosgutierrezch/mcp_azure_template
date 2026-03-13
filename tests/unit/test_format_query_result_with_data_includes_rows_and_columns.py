import json

from mcp_server_azure.tools.common import _format_query_result


def test_format_query_result_with_data_includes_rows_and_columns():
    data = [{"id": 1, "name": "Ana"}]

    result = json.loads(_format_query_result(data, columns=["id", "name"]))

    assert result["rows"] == 1
    assert result["columns"] == ["id", "name"]
    assert result["data"] == data
