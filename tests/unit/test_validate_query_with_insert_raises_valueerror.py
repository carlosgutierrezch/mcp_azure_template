import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_insert_raises_valueerror():
    with pytest.raises(ValueError, match="Only SELECT"):
        _validate_read_only_query("INSERT INTO dbo.Users VALUES (1, 'test')")
