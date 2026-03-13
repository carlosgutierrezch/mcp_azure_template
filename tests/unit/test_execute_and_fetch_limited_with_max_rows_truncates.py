from unittest.mock import MagicMock

from mcp_server_azure.tools.common import _execute_and_fetch_limited


def test_execute_and_fetch_limited_with_max_rows_truncates():
    mock_result = MagicMock()
    mock_result.keys.return_value = ["id"]
    # Simula: 2 filas en el primer batch, luego 1 más (que indica truncamiento)
    mock_result.fetchmany.side_effect = [
        [(1,), (2,)],
        [(3,)],  # fetchmany(1) para verificar si hay más
    ]

    mock_conn = MagicMock()
    mock_conn.execute.return_value = mock_result
    mock_conn.execution_options.return_value = mock_conn

    data, truncated = _execute_and_fetch_limited(
        mock_conn, "SELECT id FROM big_table", max_rows=2, return_truncation=True
    )

    assert len(data) == 2
    assert truncated is True
