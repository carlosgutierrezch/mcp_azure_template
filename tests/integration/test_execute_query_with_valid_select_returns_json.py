import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.execute_query import execute_query


def test_execute_query_with_valid_select_returns_json():
    """Integración: execute_query valida, conecta, ejecuta y formatea."""
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id", "name"]
    mock_result.fetchmany.side_effect = [
        [(1, "Ana"), (2, "Luis")],
        [],
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    with patch("mcp_server_azure.tools.execute_query.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(execute_query("SELECT TOP 10 * FROM dbo.Users"))

    parsed = json.loads(result)
    assert parsed["rows"] == 2
    assert parsed["data"][0]["name"] == "Ana"
    assert "columns" in parsed
