from mcp_server_azure.tools.common import _validate_limit


def test_validate_limit_below_minimum_returns_one():
    assert _validate_limit(0, 10) == 1
    assert _validate_limit(-5, 10) == 1
