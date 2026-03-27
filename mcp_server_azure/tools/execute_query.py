import logging
from sqlalchemy import text
from mcp.server.auth.middleware.auth_context import get_access_token
from ..auth import require_scopes
from ..table_policy import enforce_table_policy
from .common import (
    DEFAULT_QUERY_TIMEOUT_SECONDS,
    MAX_RESULT_ROWS,
    _error_response,
    _execute_and_fetch_limited,
    _format_query_result,
    _validate_read_only_query,
    get_azure_engine,
)

logger = logging.getLogger(__name__)


@require_scopes("query.read")
async def execute_query(query: str) -> str:
    """
    Execute a read-only SQL query against the ET Azure SQL database.

    Args:
        query: Single SELECT/CTE query to execute (e.g., "SELECT TOP 10 * FROM Users")
        
    Returns:
        JSON string with query results including row count, columns, and data
    """
    try:
        safe_query = _validate_read_only_query(query)

        # Table-level access control
        token = get_access_token()
        scopes = token.scopes if token else None
        policy_error = enforce_table_policy(safe_query, scopes)
        if policy_error:
            return policy_error

        engine = await get_azure_engine()
        
        with engine.connect() as connection:
            data, truncated = _execute_and_fetch_limited(
                connection,
                text(safe_query),
                max_rows=MAX_RESULT_ROWS,
                return_truncation=True,
                query_timeout_seconds=DEFAULT_QUERY_TIMEOUT_SECONDS,
            )
            columns = list(data[0].keys()) if data else []
            
        return _format_query_result(
            data,
            columns=columns,
            max_rows=MAX_RESULT_ROWS,
            truncated=truncated,
        )
    except ValueError as e:
        return _error_response(str(e), code="QUERY_VALIDATION_ERROR")
    except Exception:
        logger.exception("execute_query failed")
        return _error_response("Query execution failed", code="QUERY_EXECUTION_ERROR")

def register(mcp) -> None:
    mcp.tool()(execute_query)
