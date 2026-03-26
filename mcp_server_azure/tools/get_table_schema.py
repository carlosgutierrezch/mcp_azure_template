import json
import logging
from sqlalchemy import text
from ..auth import require_scopes
from .common import _error_response, _execute_and_fetch, _parse_table_name, get_azure_engine

logger = logging.getLogger(__name__)

@require_scopes("schema.read")
async def get_table_schema(table_name: str) -> str:
    """
    Get schema information for a specific table.

    Args:
        table_name: Name of the table (e.g., "Users" or "dbo.Projects")
        
    Returns:
        JSON string with table schema information including columns and their properties
    """
    try:
        engine = await get_azure_engine()
        schema, table = _parse_table_name(table_name)
        params = {"schema": schema, "table": table}
        
        query = text("""
            SELECT 
                COLUMN_NAME,
                DATA_TYPE,
                IS_NULLABLE,
                COLUMN_DEFAULT,
                CHARACTER_MAXIMUM_LENGTH
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = :schema
              AND TABLE_NAME = :table
            ORDER BY ORDINAL_POSITION
        """)
        
        with engine.connect() as connection:
            schema_info = _execute_and_fetch(connection, query, params)
            
            if not schema_info:
                return _error_response("Table not found", code="TABLE_NOT_FOUND")
        
        return json.dumps({
            "table": f"{schema}.{table}",
            "columns": schema_info,
            "column_count": len(schema_info)
        }, indent=2)
        
    except Exception:
        logger.exception("get_table_schema failed")
        return _error_response("Failed to get table schema", code="GET_TABLE_SCHEMA_ERROR")

def register(mcp) -> None:
    mcp.tool()(get_table_schema)
