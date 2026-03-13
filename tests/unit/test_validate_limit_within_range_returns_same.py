from mcp_server_azure.tools.common import _validate_limit


def test_validate_limit_within_range_returns_same():
    assert _validate_limit(5, 10) == 5
