from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch


def test_execute_and_fetch_passes_params_to_connection():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id"]
    mock_result.fetchmany.return_value = []

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    params = {"schema": "dbo", "table": "Users"}
    _execute_and_fetch(mock_conn, "SELECT 1", params=params)

    mock_conn.execute.assert_called_once()
    call_args = mock_conn.execute.call_args
    assert call_args[0][1] == params
