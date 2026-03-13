import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_cte_without_select_raises_valueerror():
    with pytest.raises(ValueError, match="SELECT"):
        _validate_read_only_query("WITH cte AS (VALUES(1))")
