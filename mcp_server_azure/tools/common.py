import json
import logging
import os
import re

from ..connection_engine import get_azure_engine  # noqa: F401 — re-exported for tools

MAX_RESULT_ROWS = int(os.getenv("MAX_RESULT_ROWS", "1000"))
FETCH_BATCH_SIZE = int(os.getenv("FETCH_BATCH_SIZE", "200"))
DEFAULT_QUERY_TIMEOUT_SECONDS = int(os.getenv("QUERY_TIMEOUT_SECONDS", "30"))

logger = logging.getLogger(__name__)

_READ_ONLY_BLOCKED_KEYWORDS = re.compile(
    r"\b(?:"
    r"insert|update|delete|merge|drop|alter|create|truncate|"
    r"exec|execute|grant|revoke|deny|into"
    r")\b",
    flags=re.IGNORECASE,
)

def _remove_sql_comments_and_literals(query: str) -> str:
    """
    Remove SQL comments and string literals to simplify security validation.
    """

    without_block_comments = re.sub(r"/\*.*?\*/", " ", query, flags=re.DOTALL)
    without_line_comments = re.sub(r"--.*?$", " ", without_block_comments, flags=re.MULTILINE)
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", without_line_comments)
    return without_literals


_CTE_NAME_RE = re.compile(
    r"(?:\bWITH\b|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(",
    flags=re.IGNORECASE,
)

_TABLE_REF_RE = re.compile(
    r"(?:\bFROM\b|\bJOIN\b)\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)",
    flags=re.IGNORECASE,
)


def _extract_table_references(sql: str) -> set[str]:
    """Extract table references from a read-only SQL query.

    Returns a set of lowercased ``schema.table`` strings.  Tables without
    an explicit schema default to ``dbo`` (matching ``_parse_table_name``).
    CTE names defined in WITH clauses are excluded.
    """
    sanitized = _remove_sql_comments_and_literals(sql)
    cte_names = {m.group(1).lower() for m in _CTE_NAME_RE.finditer(sanitized)}

    tables: set[str] = set()
    for m in _TABLE_REF_RE.finditer(sanitized):
        schema = (m.group(1) or "dbo").lower()
        table = m.group(2).lower()
        if table not in cte_names:
            tables.add(f"{schema}.{table}")
    return tables


def _validate_read_only_query(query: str) -> str:
    """
    Validate that a query is a single read-only statement.

    Rules:
    - Exactly one statement (optional trailing semicolon).
    - Must start with SELECT or WITH.
    - Must not contain write/DDL keywords.
    """

    if not query or not query.strip():
        raise ValueError("Query cannot be empty")

    original = query.strip()
    sanitized = _remove_sql_comments_and_literals(original).strip()

    if not sanitized:
        raise ValueError("Query cannot be empty")

    # Allow only one statement. A trailing semicolon is accepted.
    normalized = sanitized
    while normalized.endswith(";"):
        normalized = normalized[:-1].rstrip()
    if ";" in normalized:
        raise ValueError("Only a single SQL statement is allowed")

    lowered = normalized.lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise ValueError("Only SELECT queries are allowed")

    if lowered.startswith("with") and "select" not in lowered:
        raise ValueError("WITH queries must resolve to a SELECT")

    if _READ_ONLY_BLOCKED_KEYWORDS.search(lowered):
        raise ValueError("Read-only query validation failed")

    # Return original query without trailing semicolon for execution consistency.
    return original.rstrip(";").rstrip()


def _validate_identifier(identifier: str, identifier_name: str = "identifier") -> str:
    """
    Validate SQL identifier token (schema/table/column component).
    """

    if not identifier or not identifier.strip():
        raise ValueError(f"{identifier_name} cannot be empty")

    token = identifier.strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
        raise ValueError(f"Invalid {identifier_name}: '{identifier}'")

    return token


def _parse_table_name(table_name: str) -> tuple[str, str]:
    """
    Parse table name into (schema, table), defaulting schema to dbo.
    """

    if "." in table_name:
        schema, table = table_name.split(".", 1)
        return _validate_identifier(schema, "schema"), _validate_identifier(table, "table")

    return "dbo", _validate_identifier(table_name, "table")



def _execute_and_fetch(connection, query, params=None):
    """
    Execute a SQL query and fetch all results as a list of dictionaries.
    Args:
        connection: A database connection object with execute() method.
        query (str): The SQL query string to execute.
        params (dict, optional): Query parameters for parameterized queries. Defaults to None.
    Returns:
        list: A list of dictionaries where each dictionary represents a row,
              with column names as keys and row values as values.
    Example:
        >>> result = _execute_and_fetch(conn, "SELECT id, name FROM users WHERE id = ?", {"id": 1})
        >>> # Returns: [{"id": 1, "name": "John"}]
    """
    
    return _execute_and_fetch_limited(
        connection,
        query,
        params=params,
        max_rows=None,
        return_truncation=False,
        query_timeout_seconds=DEFAULT_QUERY_TIMEOUT_SECONDS,
    )


def _execute_and_fetch_limited(
    connection,
    query,
    params=None,
    *,
    max_rows=MAX_RESULT_ROWS,
    return_truncation=False,
    query_timeout_seconds=DEFAULT_QUERY_TIMEOUT_SECONDS,
):
    """
    Execute query and fetch rows in batches to avoid unbounded memory usage.
    """
    exec_connection = connection
    if query_timeout_seconds and query_timeout_seconds > 0:
        try:
            exec_connection = connection.execution_options(timeout=query_timeout_seconds)
        except Exception:
            logger.debug("Dialect does not support timeout execution option", exc_info=True)

    result = exec_connection.execute(query, params or {})
    columns = list(result.keys())
    data = []
    truncated = False

    while True:
        remaining = None if max_rows is None else max_rows - len(data)
        if remaining is not None and remaining <= 0:
            truncated = bool(result.fetchmany(1))
            break

        batch_size = FETCH_BATCH_SIZE if remaining is None else max(1, min(FETCH_BATCH_SIZE, remaining))
        rows = result.fetchmany(batch_size)
        if not rows:
            break

        data.extend([dict(zip(columns, row)) for row in rows])

    if return_truncation:
        return data, truncated
    return data


def _format_query_result(data, columns=None, **metadata):
    """
    Format query result data into a JSON string.
    Args:
        data: The query result data (typically a list of rows or records).
        columns (optional): List of column names or metadata about the columns.
        **metadata: Additional metadata key-value pairs to include in the result.
    Returns:
        str: A JSON-formatted string containing:
            - rows: The number of rows in the data
            - data: The actual query result data
            - columns: Column information (if provided)
            - Any additional metadata passed as keyword arguments
    Example:
        >>> result = _format_query_result([{"id": 1, "name": "John"}], 
        ...                                columns=["id", "name"],
        ...                                query_time="0.5s")
        >>> print(result)
        {
          "rows": 1,
          "data": [{"id": 1, "name": "John"}],
          "columns": ["id", "name"],
          "query_time": "0.5s"
    """
    
    result_dict = {
        "rows": len(data),
        "data": data,
        **metadata
    }
    
    if columns is not None:
        result_dict["columns"] = columns
    
    return json.dumps(result_dict, indent=2, default=str)


def _error_response(message: str, code: str = "ERROR") -> str:
    return json.dumps({"error": message, "code": code}, indent=2)
