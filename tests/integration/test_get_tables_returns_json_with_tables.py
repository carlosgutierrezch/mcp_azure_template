import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.get_tables import get_tables


def test_get_tables_returns_json_with_tables():
    """Integración: get_tables conecta, ejecuta query de INFORMATION_SCHEMA y formatea."""
    fake_row_1 = MagicMock()
    fake_row_1.TABLE_SCHEMA = "dbo"
    fake_row_1.TABLE_NAME = "Users"

    fake_row_2 = MagicMock()
    fake_row_2.TABLE_SCHEMA = "dbo"
    fake_row_2.TABLE_NAME = "Projects"

    mock_result = MagicMock()
    mock_result.fetchall.return_value = [fake_row_1, fake_row_2]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    with patch("mcp_server_azure.tools.get_tables.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(get_tables())

    parsed = json.loads(result)
    assert parsed["count"] == 2
    assert parsed["tables"][0]["schema"] == "dbo"
    assert parsed["tables"][0]["name"] == "Users"
    assert parsed["tables"][0]["full_name"] == "dbo.Users"
