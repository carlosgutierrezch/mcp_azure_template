import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_update_raises_valueerror():
    with pytest.raises(ValueError, match="Only SELECT"):
        _validate_read_only_query("UPDATE dbo.Users SET name = 'x'")
