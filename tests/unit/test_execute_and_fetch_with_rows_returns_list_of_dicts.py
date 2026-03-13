from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch


def test_execute_and_fetch_with_rows_returns_list_of_dicts():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id", "name"]
    mock_result.fetchmany.side_effect = [
        [(1, "Ana"), (2, "Luis")],
        [],
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    result = _execute_and_fetch(mock_conn, "SELECT id, name FROM users")

    assert result == [
        {"id": 1, "name": "Ana"},
        {"id": 2, "name": "Luis"},
    ]
