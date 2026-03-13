import pytest

from mcp_server_azure.tools.common import _validate_read_only_query


def test_validate_query_with_multi_statement_raises_valueerror():
    with pytest.raises(ValueError, match="single SQL statement"):
        _validate_read_only_query("SELECT 1; SELECT 2")
