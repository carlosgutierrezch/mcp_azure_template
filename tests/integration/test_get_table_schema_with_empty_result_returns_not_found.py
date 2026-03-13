import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.get_table_schema import get_table_schema


def test_get_table_schema_with_empty_result_returns_not_found():
    """Integración: get_table_schema retorna TABLE_NOT_FOUND si la tabla no existe."""
    mock_result = MagicMock()
    mock_result.keys.return_value = ["COLUMN_NAME"]
    mock_result.fetchmany.return_value = []

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    with patch("mcp_server_azure.tools.get_table_schema.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(get_table_schema("dbo.TablaQueNoExiste"))

    parsed = json.loads(result)
    assert parsed["code"] == "TABLE_NOT_FOUND"
