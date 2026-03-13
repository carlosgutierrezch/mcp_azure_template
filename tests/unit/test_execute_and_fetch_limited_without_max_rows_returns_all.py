from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch_limited


def test_execute_and_fetch_limited_without_max_rows_returns_all():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id"]
    mock_result.fetchmany.side_effect = [
        [(1,), (2,), (3,)],
        [],
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    result = _execute_and_fetch_limited(
        mock_conn, "SELECT id FROM t", max_rows=None, return_truncation=False
    )

    assert len(result) == 3
    assert result == [{"id": 1}, {"id": 2}, {"id": 3}]
