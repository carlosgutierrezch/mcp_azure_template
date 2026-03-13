from mcp_server_azure.tools.common import _validate_limit


def test_validate_limit_with_negative_returns_one():
    assert _validate_limit(-100, 50) == 1
