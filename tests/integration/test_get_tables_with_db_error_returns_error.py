import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.get_tables import get_tables


def test_get_tables_with_db_error_returns_error():
    """Integración: get_tables maneja errores de conexión."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = Exception("timeout")

    with patch("mcp_server_azure.tools.get_tables.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(get_tables())

    parsed = json.loads(result)
    assert parsed["code"] == "GET_TABLES_ERROR"
    assert "error" in parsed
