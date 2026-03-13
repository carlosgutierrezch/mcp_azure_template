import json

from mcp_server_azure.tools.common import _error_response


def test_error_response_with_custom_code_returns_custom_json():
    result = json.loads(_error_response("no encontrado", code="NOT_FOUND"))

    assert result["error"] == "no encontrado"
    assert result["code"] == "NOT_FOUND"
