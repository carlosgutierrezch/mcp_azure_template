import pytest

from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_semicolon_raises_valueerror():
    with pytest.raises(ValueError, match="Invalid"):
        _validate_identifier("Users;DROP")
