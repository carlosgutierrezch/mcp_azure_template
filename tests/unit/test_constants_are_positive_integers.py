from mcp_server_azure.tools.common import (
    MAX_QUERY_LIMIT,
    MAX_SAMPLE_LIMIT,
    MAX_BATCH_SIZE,
    MAX_RESULT_ROWS,
    FETCH_BATCH_SIZE,
    DEFAULT_QUERY_TIMEOUT_SECONDS,
)


def test_constants_are_positive_integers():
    for name, value in [
        ("MAX_QUERY_LIMIT", MAX_QUERY_LIMIT),
        ("MAX_SAMPLE_LIMIT", MAX_SAMPLE_LIMIT),
        ("MAX_BATCH_SIZE", MAX_BATCH_SIZE),
        ("MAX_RESULT_ROWS", MAX_RESULT_ROWS),
        ("FETCH_BATCH_SIZE", FETCH_BATCH_SIZE),
        ("DEFAULT_QUERY_TIMEOUT_SECONDS", DEFAULT_QUERY_TIMEOUT_SECONDS),
    ]:
        assert isinstance(value, int), f"{name} should be int, got {type(value)}"
        assert value > 0, f"{name} should be positive, got {value}"
