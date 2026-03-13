import json

from mcp_server_azure.tools.common import _error_response


def test_error_response_with_default_code_returns_error_json():
    result = json.loads(_error_response("algo falló"))

    assert result["error"] == "algo falló"
    assert result["code"] == "ERROR"
