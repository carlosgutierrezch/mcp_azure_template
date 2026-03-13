import json
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch

from mcp_server_azure.tools.execute_query import execute_query


def test_execute_query_with_db_error_returns_execution_error():
    """Integración: execute_query maneja excepciones de BD sin exponer detalles."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = Exception("connection refused")

    with patch("mcp_server_azure.tools.execute_query.get_azure_engine", new_callable=AsyncMock, return_value=mock_engine):
        result = asyncio.run(execute_query("SELECT 1"))

    parsed = json.loads(result)
    assert parsed["code"] == "QUERY_EXECUTION_ERROR"
    assert "connection refused" not in parsed["error"]
