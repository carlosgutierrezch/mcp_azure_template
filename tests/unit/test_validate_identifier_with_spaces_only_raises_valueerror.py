import pytest

from mcp_server_azure.tools.common import _validate_identifier


def test_validate_identifier_with_spaces_only_raises_valueerror():
    with pytest.raises(ValueError, match="cannot be empty"):
        _validate_identifier("   ")
