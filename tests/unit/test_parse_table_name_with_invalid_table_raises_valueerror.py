import pytest

from mcp_server_azure.tools.common import _parse_table_name


def test_parse_table_name_with_invalid_table_raises_valueerror():
    with pytest.raises(ValueError, match="Invalid table"):
        _parse_table_name("dbo.Users;DROP")
