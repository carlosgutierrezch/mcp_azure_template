from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch


def test_execute_and_fetch_with_no_rows_returns_empty_list():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id"]
    mock_result.fetchmany.return_value = []

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    result = _execute_and_fetch(mock_conn, "SELECT id FROM users WHERE 1=0")

    assert result == []
