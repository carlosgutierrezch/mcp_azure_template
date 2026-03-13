from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch_limited


def test_execute_and_fetch_limited_with_return_truncation_returns_flag():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id"]
    mock_result.fetchmany.side_effect = [
        [(1,)],
        [],  # No hay más filas → truncated = False
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    data, truncated = _execute_and_fetch_limited(
        mock_conn, "SELECT id FROM t", max_rows=10, return_truncation=True
    )

    assert len(data) == 1
    assert truncated is False
