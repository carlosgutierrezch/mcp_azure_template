import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.get_table_schema import get_table_schema


def test_get_table_schema_with_valid_table_returns_columns():
    """Integración: get_table_schema parsea nombre, conecta, ejecuta y formatea."""
    mock_result = MagicMock()
    mock_result.keys.return_value = [
        "COLUMN_NAME", "DATA_TYPE", "IS_NULLABLE",
        "COLUMN_DEFAULT", "CHARACTER_MAXIMUM_LENGTH",
    ]
    mock_result.fetchmany.side_effect = [
        [
            ("id", "int", "NO", None, None),
            ("name", "nvarchar", "YES", None, 255),
        ],
        [],
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    with patch("mcp_server_azure.tools.get_table_schema.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(get_table_schema("dbo.Users"))

    parsed = json.loads(result)
    assert parsed["table"] == "dbo.Users"
    assert parsed["column_count"] == 2
    assert parsed["columns"][0]["COLUMN_NAME"] == "id"
