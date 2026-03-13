import pytest

from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_leading_number_raises_valueerror():
    with pytest.raises(ValueError, match="Invalid"):
        _validate_identifier("123abc")
