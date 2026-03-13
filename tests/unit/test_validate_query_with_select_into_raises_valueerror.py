import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_select_into_raises_valueerror():
    with pytest.raises(ValueError, match="Read-only"):
        _validate_read_only_query("SELECT * INTO #tmp FROM dbo.Users")
