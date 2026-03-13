import json
import asyncio

from mcp_server_azure.tools.execute_query import execute_query


def test_execute_query_with_invalid_query_returns_validation_error():
    """Integración: execute_query rechaza DELETE sin tocar la BD."""
    result = asyncio.run(execute_query("DELETE FROM dbo.Users"))

    parsed = json.loads(result)
    assert parsed["code"] == "QUERY_VALIDATION_ERROR"
    assert "error" in parsed
