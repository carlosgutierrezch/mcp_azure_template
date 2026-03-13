from mcp_server_azure.tools.common import _validate_limit


def test_validate_limit_above_maximum_returns_max():
    assert _validate_limit(15, 10) == 10
    assert _validate_limit(999, 100) == 100
