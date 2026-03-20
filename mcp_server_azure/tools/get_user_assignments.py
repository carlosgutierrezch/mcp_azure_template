import logging

from sqlalchemy import text

from ..auth import require_scopes
from .common import (
    DEFAULT_QUERY_TIMEOUT_SECONDS,
    MAX_RESULT_ROWS,
    _error_response,
    _execute_and_fetch_limited,
    _format_query_result,
    get_azure_engine,
)

logger = logging.getLogger(__name__)


@require_scopes("hr:read")
async def get_user_assignments(under_pct: int = 100) -> str:
    """
    Get users (ilitios) whose total active dedication across active projects
    is below a given percentage. Excludes placeholder assignments (Dedication = 0).

    Args:
        under_pct: Dedication threshold. Returns users with total dedication
                   strictly below this value. Defaults to 100.

    Returns:
        JSON with users and their total dedication percentage.
    """
    try:
        engine = await get_azure_engine()

        sql = text("""
            SELECT
                u.Id,
                u.DisplayName,
                COALESCE(SUM(pt.Dedication), 0) AS TotalDedication
            FROM Users u
            LEFT JOIN (
                SELECT pt.UserID, pt.Dedication
                FROM ProjectTeam pt
                INNER JOIN Projects p ON pt.ProjectID = p.Id
                WHERE pt.Active = 1
                  AND pt.Dedication > 0
                  AND p.State = 2
            ) pt ON pt.UserID = u.Id
            WHERE u.Visible = 1
            GROUP BY u.Id, u.DisplayName
            HAVING COALESCE(SUM(pt.Dedication), 0) < :under_pct
            ORDER BY COALESCE(SUM(pt.Dedication), 0) ASC, u.DisplayName
        """)

        with engine.connect() as connection:
            data, truncated = _execute_and_fetch_limited(
                connection, sql, {"under_pct": under_pct},
                max_rows=MAX_RESULT_ROWS,
                return_truncation=True,
                query_timeout_seconds=DEFAULT_QUERY_TIMEOUT_SECONDS,
            )
            columns = list(data[0].keys()) if data else []

        return _format_query_result(
            data, columns=columns,
            max_rows=MAX_RESULT_ROWS, truncated=truncated,
        )
    except Exception:
        logger.exception("get_user_assignments failed")
        return _error_response(
            "Failed to get user assignments", code="USER_ASSIGNMENTS_ERROR"
        )


def register(mcp) -> None:
    mcp.tool()(get_user_assignments)
