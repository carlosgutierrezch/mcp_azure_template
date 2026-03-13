import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.get_table_schema import get_table_schema


def test_get_table_schema_with_invalid_name_returns_error():
    """Integración: get_table_schema rechaza nombres inválidos antes de tocar la BD."""
    mock_engine = MagicMock()

    with patch("mcp_server_azure.tools.get_table_schema.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(get_table_schema("dbo.Users;DROP"))

    parsed = json.loads(result)
    assert parsed["code"] == "GET_TABLE_SCHEMA_ERROR"
    assert "error" in parsed
