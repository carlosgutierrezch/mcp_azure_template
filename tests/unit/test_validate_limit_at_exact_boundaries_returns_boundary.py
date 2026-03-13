from mcp_server_azure.tools.common import _validate_limit


def test_validate_limit_at_exact_boundaries_returns_boundary():
    assert _validate_limit(1, 10) == 1
    assert _validate_limit(10, 10) == 10
