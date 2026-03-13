import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_whitespace_only_raises_valueerror():
    with pytest.raises(ValueError, match="empty"):
        _validate_read_only_query("   ")
